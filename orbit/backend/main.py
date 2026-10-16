"""Orbit backend: FastAPI application, REST routes and WebSockets.

Run with:  uvicorn backend.main:app --port 8000
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import shutil
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse

from . import db
from .agent.manager import manager
from .config import ORBIT_DIR, get_config
from .models import (
    ArtifactWriteRequest,
    CreateSessionRequest,
    EventType,
    FileCreateRequest,
    FileDeleteRequest,
    FileRenameRequest,
    FileWriteRequest,
    ModelsResponse,
    SettingsPayload,
    UpdateSessionRequest,
)
from .safety.approvals import approvals
from .safety.blocklist import HARD_BLOCK_PATTERNS
from .safety.path_guard import PathEscapeError, PathGuard
from .services import artifacts as art
from .services import browser as browser_svc
from .services import checkpoints
from .services import revert as revert_svc
from .services import web as web_svc
from .services import workspace as ws
from .services.events import bus
from .services.ollama_client import OllamaError, get_client
from .services.terminal import create_terminal, terminal_backend_name
from .tools import registry  # noqa: F401  (registers all tools)

logger = logging.getLogger("orbit")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DEFAULT_SETTINGS_KEY = "agent_settings"


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    cfg = get_config()
    logger.info("Orbit backend starting. Ollama: %s  DB: %s", cfg.ollama_host, cfg.settings.database_path)
    logger.info("Terminal backend: %s", terminal_backend_name())
    if not browser_svc.browser_available():
        logger.info("Playwright not installed - the browser_task tool is disabled (optional).")
    if not web_svc.search_available():
        logger.info("ddgs not installed - the web_search tool is disabled (optional).")
    yield
    await manager.shutdown()
    await browser_svc.shutdown()
    await get_client().aclose()


app = FastAPI(title="Orbit", version="1.0.0", lifespan=lifespan)

_cfg = get_config()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        _cfg.settings.frontend_origin,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _session_or_404(session_id: str) -> dict[str, Any]:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return session


def _guard_for(session: dict[str, Any]) -> PathGuard:
    workspace = session.get("workspace") or ""
    if not workspace:
        raise HTTPException(status_code=400, detail="This session has no workspace")
    try:
        return PathGuard(workspace)
    except (OSError, NotADirectoryError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid workspace: {exc}") from exc


def _resolve_workspace(workspace: str | None, session_id: str | None) -> PathGuard:
    """Accept either a session id or an explicit workspace path."""
    if session_id:
        return _guard_for(_session_or_404(session_id))
    if not workspace:
        raise HTTPException(status_code=400, detail="Provide either session_id or workspace")
    path = Path(workspace).expanduser()
    if not path.is_dir():
        raise HTTPException(status_code=400, detail=f"Not a directory: {path}")
    return PathGuard(path)


def _session_out(session: dict[str, Any]) -> dict[str, Any]:
    handle = manager.get(session["id"])
    out = dict(session)
    out["current_task"] = handle.current_task if handle else ""
    out["last_action"] = handle.last_action if handle else ""
    if handle and not handle.task.done():
        out["status"] = handle.status if handle.status != "running" else "running"
        out["current_task"] = handle.current_task or out.get("current_task", "")
    return out


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health() -> dict[str, Any]:
    cfg = get_config()
    client = get_client()
    online = await client.is_online()
    return {
        "status": "ok",
        "ollama_online": online,
        "ollama_host": cfg.ollama_host,
        "default_model": cfg.default_model,
        "database": str(cfg.settings.database_path),
        "terminal_backend": terminal_backend_name(),
        "browser_available": browser_svc.browser_available(),
        "web_search_available": web_svc.search_available(),
        "tools": registry.names(),
        "active_runs": manager.stats(),
    }


@app.get("/api/models", response_model=ModelsResponse)
async def models(model: str | None = None, refresh: bool = False) -> ModelsResponse:
    cfg = get_config()
    client = get_client()
    if not await client.is_online():
        return ModelsResponse(
            online=False,
            default_model=cfg.default_model,
            error=(
                f"Ollama is not reachable at {cfg.ollama_host}. Start it with `ollama serve` "
                "(or launch the Ollama desktop app), then click Refresh."
            ),
        )
    try:
        installed = await client.list_models()
        resolved, notice = await client.resolve_default_model(model)
    except OllamaError as exc:
        return ModelsResponse(online=False, default_model=cfg.default_model, error=str(exc))
    return ModelsResponse(
        online=True,
        models=installed,  # type: ignore[arg-type]
        default_model=cfg.default_model,
        resolved_default=resolved,
        notice=notice,
    )


@app.get("/api/ollama/status")
async def ollama_status() -> dict[str, Any]:
    cfg = get_config()
    client = get_client()
    online = await client.is_online()
    version = await client.version() if online else ""
    models_list: list[str] = []
    notice = ""
    if online:
        with contextlib.suppress(OllamaError):
            models_list = [m["name"] for m in await client.list_models()]
            _, notice = await client.resolve_default_model()
    return {
        "online": online,
        "host": cfg.ollama_host,
        "version": version,
        "models": models_list,
        "default_model": cfg.default_model,
        "notice": notice,
        "error": "" if online else f"Ollama is not running at {cfg.ollama_host}.",
    }


@app.get("/api/tools")
async def tools() -> list[dict[str, Any]]:
    cfg = get_config()
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "enabled": cfg.tool_enabled(spec.name),
            "mutating": spec.mutating,
            "schema": spec.parameters,
        }
        for spec in registry.all_specs()
    ]


@app.get("/api/safety")
async def safety_info() -> dict[str, Any]:
    cfg = get_config()
    return {
        "hard_blocked_patterns": HARD_BLOCK_PATTERNS,
        "allow_commands": cfg.yaml.safety.allow_commands,
        "deny_commands": cfg.yaml.safety.deny_commands,
        "blocked_commands": cfg.yaml.safety.blocked_commands,
        "edge": "The blocked list is never auto-approved, in any approval mode.",
    }


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def _default_settings() -> dict[str, Any]:
    cfg = get_config()
    return {
        "temperature": cfg.temperature,
        "num_ctx": cfg.num_ctx,
        "max_steps": cfg.max_steps,
        "system_prompt_extra": cfg.settings.system_prompt_extra,
        "disabled_tools": list(cfg.yaml.tools.disabled),
    }


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    stored = db.kv_get(DEFAULT_SETTINGS_KEY, {}) or {}
    return {**_default_settings(), **stored}


@app.put("/api/settings")
async def put_settings(payload: SettingsPayload) -> dict[str, Any]:
    data = payload.model_dump()
    db.kv_set(DEFAULT_SETTINGS_KEY, data)
    return {**data, "saved": True}


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
@app.post("/api/sessions")
async def create_session(payload: CreateSessionRequest) -> dict[str, Any]:
    workspace = Path(payload.workspace).expanduser()
    if not workspace.is_dir():
        raise HTTPException(status_code=400, detail=f"Workspace is not a directory: {workspace}")
    cfg = get_config()
    client = get_client()
    model = payload.model
    notice = ""
    if not model:
        try:
            model, notice = await client.resolve_default_model()
        except OllamaError:
            model = cfg.default_model
    settings = db.kv_get(DEFAULT_SETTINGS_KEY, {}) or {}
    title = payload.title or workspace.name or "Session"
    session = db.create_session(
        title=title,
        workspace=str(workspace.resolve()),
        model=model,
        mode=payload.mode,
        approval_mode=payload.approval_mode,
        meta={
            "num_ctx": settings.get("num_ctx", cfg.num_ctx),
            "temperature": settings.get("temperature", cfg.temperature),
            "max_steps": settings.get("max_steps", cfg.max_steps),
            "system_prompt_extra": settings.get("system_prompt_extra", ""),
            "native_tools": True,
        },
    )
    out = _session_out(session)
    if notice:
        out["notice"] = notice
    return out


@app.get("/api/sessions")
async def list_sessions() -> list[dict[str, Any]]:
    return [_session_out(s) for s in db.list_sessions()]


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str) -> dict[str, Any]:
    return _session_out(_session_or_404(session_id))


@app.patch("/api/sessions/{session_id}")
async def update_session(session_id: str, payload: UpdateSessionRequest) -> dict[str, Any]:
    _session_or_404(session_id)
    fields = {k: v for k, v in payload.model_dump().items() if v is not None}
    if "workspace" in fields:
        fields["workspace"] = str(Path(fields["workspace"]).expanduser().resolve())
    session = db.update_session(session_id, **fields)
    return _session_out(session)  # type: ignore[arg-type]


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, Any]:
    session = _session_or_404(session_id)
    await manager.cancel_and_wait(session_id)
    approvals.clear_session(session_id)
    with contextlib.suppress(Exception):
        guard = PathGuard(session["workspace"]) if session.get("workspace") else None
        if guard:
            art.cleanup_session(guard, session_id)
            checkpoints.cleanup_session(guard, session_id)
    db.delete_session(session_id)
    bus.emit(EventType.SESSION_UPDATE, session_id, status="deleted")
    return {"deleted": session_id}


@app.get("/api/sessions/{session_id}/messages")
async def get_messages(session_id: str) -> list[dict[str, Any]]:
    _session_or_404(session_id)
    return db.get_messages(session_id)


@app.post("/api/sessions/{session_id}/run")
async def run_session(session_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    session = _session_or_404(session_id)
    goal = str(payload.get("goal") or "").strip()
    if not goal:
        raise HTTPException(status_code=400, detail="goal is required")
    handle = await manager.start(session, goal)
    return handle.snapshot()


@app.post("/api/sessions/{session_id}/stop")
async def stop_session(session_id: str) -> dict[str, Any]:
    _session_or_404(session_id)
    cancelled = manager.cancel(session_id)
    approvals.clear_session(session_id)
    return {"stopped": cancelled}


@app.get("/api/sessions/{session_id}/export")
async def export_session(session_id: str) -> PlainTextResponse:
    session = _session_or_404(session_id)
    rows = db.get_messages(session_id)
    changes = db.list_changes(session_id)
    guard = PathGuard(session["workspace"]) if session.get("workspace") else None
    parts = [
        f"# {session['title']}",
        "",
        f"- Session: `{session_id}`",
        f"- Workspace: `{session['workspace']}`",
        f"- Model: `{session['model']}`",
        f"- Mode: {session['mode']} / approval: {session['approval_mode']}",
        f"- Created: {session['created_at']}",
        "",
        "## Conversation",
        "",
    ]
    for row in rows:
        role = row["role"]
        content = (row.get("content") or "").strip()
        if row.get("tool_calls"):
            names = ", ".join(c.get("name", "") for c in row["tool_calls"])
            parts.append(f"**Assistant** (tool calls: {names})")
        elif role == "tool":
            parts.append(f"**Tool result** ({row.get('tool_name')})")
        else:
            parts.append(f"**{role.title()}**")
        if content:
            parts.append("```text" if role == "tool" else "")
            parts.append(content[:4000])
            if role == "tool":
                parts.append("```")
        parts.append("")
    if changes:
        parts += ["## Files changed", ""]
        for change in changes:
            flag = " (reverted)" if change["reverted"] else ""
            parts.append(f"- `{change['path']}` {change['kind']} +{change['added']}/-{change['removed']}{flag}")
        parts.append("")
    if guard:
        for name in (art.PLAN, art.WALKTHROUGH, art.TASK_LIST):
            content = art.read_artifact(guard, session_id, name)
            if content.strip():
                parts += [f"## Artifact: {name}", "", content, ""]
    return PlainTextResponse("\n".join(parts), media_type="text/markdown; charset=utf-8")


# ---------------------------------------------------------------------------
# Changes / checkpoints / revert
# ---------------------------------------------------------------------------
@app.get("/api/sessions/{session_id}/changes")
async def list_changes(session_id: str) -> dict[str, Any]:
    _session_or_404(session_id)
    changes = db.list_changes(session_id)
    total_added = sum(c["added"] for c in changes if not c["reverted"])
    total_removed = sum(c["removed"] for c in changes if not c["reverted"])
    files = {}
    for change in changes:
        entry = files.setdefault(change["path"], {"path": change["path"], "added": 0, "removed": 0, "changes": 0, "reverted": True})
        entry["changes"] += 1
        if not change["reverted"]:
            entry["reverted"] = False
            entry["added"] += change["added"]
            entry["removed"] += change["removed"]
    return {
        "changes": [
            {
                "id": c["id"],
                "session_id": c["session_id"],
                "step": c["step"],
                "path": c["path"],
                "kind": c["kind"],
                "added": c["added"],
                "removed": c["removed"],
                "reverted": c["reverted"],
                "created_at": c["created_at"],
            }
            for c in changes
        ],
        "files": sorted(files.values(), key=lambda f: f["path"]),
        "total_added": total_added,
        "total_removed": total_removed,
    }


@app.get("/api/sessions/{session_id}/diff/{change_id}")
async def get_diff(session_id: str, change_id: int) -> dict[str, Any]:
    session = _session_or_404(session_id)
    change = db.get_change(change_id)
    if not change or change["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Change not found")
    return {
        "id": change["id"],
        "path": change["path"],
        "kind": change["kind"],
        "before": change["before"] or "",
        "after": change["after"] or "",
        "diff": checkpoints.unified_diff(change["before"], change["after"], change["path"]),
        "added": change["added"],
        "removed": change["removed"],
        "reverted": bool(change["reverted"]),
    }


@app.post("/api/sessions/{session_id}/revert")
async def revert(session_id: str, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    session = _session_or_404(session_id)
    guard = _guard_for(session)
    change_id = payload.get("change_id")
    if change_id is not None:
        try:
            return revert_svc.revert_change(guard, session_id, int(change_id))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return revert_svc.revert_session(guard, session_id)


# ---------------------------------------------------------------------------
# Artifacts
# ---------------------------------------------------------------------------
@app.get("/api/sessions/{session_id}/artifacts")
async def list_artifacts(session_id: str) -> dict[str, Any]:
    session = _session_or_404(session_id)
    guard = _guard_for(session)
    items = art.list_artifacts(guard, session_id)
    for item in items:
        item["content"] = art.read_artifact(guard, session_id, item["name"])
    tasks = art.parse_task_list(art.read_artifact(guard, session_id, art.TASK_LIST))
    return {"artifacts": items, "tasks": tasks}


@app.get("/api/sessions/{session_id}/artifacts/{name}")
async def get_artifact(session_id: str, name: str) -> dict[str, Any]:
    session = _session_or_404(session_id)
    guard = _guard_for(session)
    content = art.read_artifact(guard, session_id, name)
    return {"name": name, "content": content, "exists": bool(content)}


@app.put("/api/sessions/{session_id}/artifacts/{name}")
async def put_artifact(session_id: str, name: str, payload: ArtifactWriteRequest) -> dict[str, Any]:
    session = _session_or_404(session_id)
    guard = _guard_for(session)
    written = art.write_artifact(guard, session_id, name, payload.content)
    bus.emit(EventType.ARTIFACT_UPDATE, session_id, name=written, content=payload.content)
    if written == art.TASK_LIST:
        bus.emit(EventType.PLAN_UPDATE, session_id, tasks=art.parse_task_list(payload.content), content=payload.content)
    return {"name": written, "ok": True}


# ---------------------------------------------------------------------------
# Manager view
# ---------------------------------------------------------------------------
@app.get("/api/manager")
async def manager_view() -> dict[str, Any]:
    sessions = {s["id"]: s for s in db.list_sessions()}
    cards = []
    for run in manager.active():
        session = sessions.get(run["session_id"], {})
        cards.append(
            {
                **run,
                "title": session.get("title", run["session_id"]),
                "workspace": session.get("workspace", ""),
                "mode": session.get("mode", ""),
                "approval_mode": session.get("approval_mode", ""),
            }
        )
    idle = []
    active_ids = {c["session_id"] for c in cards}
    for session in sessions.values():
        if session["id"] in active_ids:
            continue
        idle.append(
            {
                "session_id": session["id"],
                "title": session["title"],
                "workspace": session["workspace"],
                "model": session["model"],
                "mode": session["mode"],
                "approval_mode": session["approval_mode"],
                "status": session["status"],
                "current_task": "",
                "last_action": "",
                "step": 0,
                "running": False,
                "started_at": 0,
            }
        )
    return {"cards": cards, "idle": idle, "stats": manager.stats()}


# ---------------------------------------------------------------------------
# Workspace files (used by the UI: tree, editor, create/rename/delete)
# ---------------------------------------------------------------------------
@app.post("/api/workspace/validate")
async def validate_workspace(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    raw = str(payload.get("path") or "").strip()
    if not raw:
        return {"ok": False, "error": "Enter a folder path"}
    path = Path(raw).expanduser()
    if not path.exists():
        return {"ok": False, "error": f"Path does not exist: {path}", "resolved": str(path)}
    if not path.is_dir():
        return {"ok": False, "error": f"Not a directory: {path}", "resolved": str(path)}
    return {"ok": True, "resolved": str(path.resolve()), "name": path.name}


@app.get("/api/workspace/tree")
async def workspace_tree(
    session_id: str | None = None,
    workspace: str | None = None,
    path: str = ".",
) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        entries = ws.list_tree(guard, path, depth=1)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"path": path, "root": str(guard.root), "entries": entries}


@app.get("/api/workspace/file")
async def workspace_read_file(
    session_id: str | None = None,
    workspace: str | None = None,
    path: str = "",
) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        resolved = guard.resolve(path, must_exist=True)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if resolved.is_dir():
        raise HTTPException(status_code=400, detail="Path is a directory")
    if resolved.stat().st_size > 5_000_000:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB; open it with a dedicated editor.")
    try:
        content = resolved.read_text(encoding="utf-8")
        binary = False
    except UnicodeDecodeError:
        content = ""
        binary = True
    return {
        "path": guard.rel(resolved),
        "content": content,
        "binary": binary,
        "size": resolved.stat().st_size,
        "language": _language_for(resolved.name),
    }


def _language_for(name: str) -> str:
    ext = Path(name).suffix.lower().lstrip(".")
    mapping = {
        "py": "python", "js": "javascript", "jsx": "javascript", "ts": "typescript",
        "tsx": "typescript", "json": "json", "md": "markdown", "html": "html",
        "css": "css", "scss": "scss", "yml": "yaml", "yaml": "yaml", "toml": "ini",
        "sh": "shell", "bash": "shell", "ps1": "powershell", "bat": "bat", "cmd": "bat",
        "sql": "sql", "rs": "rust", "go": "go", "java": "java", "c": "c", "cpp": "cpp",
        "cs": "csharp", "rb": "ruby", "php": "php", "xml": "xml", "dockerfile": "dockerfile",
    }
    return mapping.get(ext, "plaintext")


@app.put("/api/workspace/file")
async def workspace_write_file(payload: FileWriteRequest, session_id: str | None = None, workspace: str | None = None) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        rel = guard.rel(payload.path)
        resolved = guard.resolve(rel)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    before = None
    if resolved.is_file():
        with contextlib.suppress(UnicodeDecodeError):
            before = resolved.read_text(encoding="utf-8")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(payload.content, encoding="utf-8", newline="")
    if session_id:
        added, removed = checkpoints.diff_stats(before, payload.content)
        db.add_change(session_id, 0, rel, "manual", before, payload.content, added, removed, "")
        bus.emit(EventType.FILE_CHANGED, session_id, path=rel, content=payload.content)
    return {"ok": True, "path": rel, "size": len(payload.content.encode("utf-8"))}


@app.post("/api/workspace/create")
async def workspace_create(payload: FileCreateRequest, session_id: str | None = None, workspace: str | None = None) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        rel = guard.rel(payload.path)
        target = guard.resolve(rel)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if target.exists():
        raise HTTPException(status_code=409, detail=f"Already exists: {rel}")
    if payload.is_dir:
        target.mkdir(parents=True, exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    if session_id:
        db.add_change(session_id, 0, rel, "manual", None, "" if not payload.is_dir else None, 0, 0, "")
        bus.emit(EventType.FILE_CHANGED, session_id, path=rel, content="", created=True)
    return {"ok": True, "path": rel, "type": "dir" if payload.is_dir else "file"}


@app.post("/api/workspace/rename")
async def workspace_rename(payload: FileRenameRequest, session_id: str | None = None, workspace: str | None = None) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        src = guard.resolve(payload.path, must_exist=True)
        dst_rel = guard.rel(payload.new_path)
        dst = guard.resolve(dst_rel)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if dst.exists():
        raise HTTPException(status_code=409, detail=f"Target already exists: {dst_rel}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    old_rel = guard.rel(src)
    if session_id:
        db.add_change(session_id, 0, old_rel, "rename", None, None, 0, 0, "")
    bus.emit(EventType.FILE_CHANGED, session_id, path=dst_rel, content=None, renamed_from=old_rel)
    return {"ok": True, "from": old_rel, "to": dst_rel}


@app.post("/api/workspace/delete")
async def workspace_delete(payload: FileDeleteRequest, session_id: str | None = None, workspace: str | None = None, recursive: bool = False) -> dict[str, Any]:
    guard = _resolve_workspace(workspace, session_id)
    try:
        target = guard.resolve(payload.path, must_exist=True)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if target == guard.root:
        raise HTTPException(status_code=400, detail="Refusing to delete the workspace root")
    rel = guard.rel(target)
    if target.is_dir():
        if not recursive:
            raise HTTPException(status_code=400, detail="Directory delete requires recursive=true")
        shutil.rmtree(target)
    else:
        before = None
        with contextlib.suppress(UnicodeDecodeError):
            before = target.read_text(encoding="utf-8")
        target.unlink()
        if session_id:
            added, removed = checkpoints.diff_stats(before, None)
            db.add_change(session_id, 0, rel, "delete", before, None, added, removed, "")
    bus.emit(EventType.FILE_CHANGED, session_id, path=rel, content=None, deleted=True)
    return {"ok": True, "path": rel}


@app.get("/api/workspace/raw")
async def workspace_raw(session_id: str | None = None, workspace: str | None = None, path: str = ""):
    guard = _resolve_workspace(workspace, session_id)
    try:
        target = guard.resolve(path, must_exist=True)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not target.is_file():
        raise HTTPException(status_code=400, detail="Not a file")
    return FileResponse(target)


@app.get("/api/workspace/preview")
async def workspace_preview(session_id: str | None = None, workspace: str | None = None, path: str = "index.html") -> HTMLResponse:
    """Serve a static HTML file from the workspace for the Preview tab."""
    guard = _resolve_workspace(workspace, session_id)
    try:
        target = guard.resolve(path, must_exist=True)
    except PathEscapeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not target.is_file() or target.suffix.lower() not in (".html", ".htm"):
        raise HTTPException(status_code=400, detail="Only .html files can be previewed this way")
    html = target.read_text(encoding="utf-8", errors="replace")
    # Rewrite relative asset URLs so css/js next to the html file load.
    base = f"/api/workspace/raw?session_id={session_id or ''}&workspace={workspace or ''}&path="
    tag = f'<base href="{base}{""}">'
    if "<head" in html:
        html = html.replace("<head", f"<head>{tag}", 1)
    else:
        html = tag + html
    return HTMLResponse(html)


# ---------------------------------------------------------------------------
# WebSockets
# ---------------------------------------------------------------------------
@app.websocket("/ws/agent")
async def ws_agent(websocket: WebSocket) -> None:
    await websocket.accept()
    cid = await bus.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            await _handle_client_message(message)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.debug("agent ws closed: %s", exc)
    finally:
        await bus.disconnect(cid)


async def _handle_client_message(message: dict[str, Any]) -> None:
    mtype = message.get("type")
    session_id = message.get("session_id")

    if mtype == "ping":
        return

    if mtype == "run" and session_id:
        session = db.get_session(session_id)
        if not session:
            bus.emit(EventType.ERROR, session_id, message="Session not found")
            return
        goal = str(message.get("goal") or "").strip()
        if not goal:
            bus.emit(EventType.ERROR, session_id, message="No goal provided")
            return
        continue_run = bool(message.get("continue_run"))
        await manager.start(session, goal, continue_run=continue_run)
        return

    if mtype == "stop" and session_id:
        manager.cancel(session_id)
        approvals.clear_session(session_id)
        return

    if mtype in ("approval", "plan_decision"):
        request_id = message.get("request_id")
        decision = message.get("decision") or ("approve" if mtype == "plan_decision" else "")
        if request_id and decision:
            approvals.resolve(str(request_id), str(decision), message.get("comment"))
        return

    if mtype == "answer":
        request_id = message.get("request_id")
        if request_id:
            approvals.submit_answer(str(request_id), str(message.get("answer") or ""))
        return


@app.websocket("/ws/terminal")
async def ws_terminal(websocket: WebSocket) -> None:
    await websocket.accept()
    terminal = None
    send_lock = asyncio.Lock()

    async def send(payload: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_text(json.dumps(payload))

    async def on_output(data: str) -> None:
        with contextlib.suppress(Exception):
            await send({"type": "output", "data": data})

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = message.get("type")
            if mtype == "start":
                if terminal is not None:
                    await terminal.close()
                workspace = str(message.get("workspace") or "").strip()
                if not workspace or not Path(workspace).is_dir():
                    await send({"type": "error", "message": f"Invalid workspace: {workspace!r}"})
                    continue
                terminal = create_terminal(
                    workspace,
                    on_output,
                    cols=int(message.get("cols") or 100),
                    rows=int(message.get("rows") or 30),
                )
                try:
                    await terminal.start()
                except Exception as exc:  # noqa: BLE001
                    await send({"type": "error", "message": f"Could not start shell: {exc}"})
                    terminal = None
                    continue
                await send({"type": "started", "backend": terminal.backend, "cwd": str(terminal.workspace)})
            elif mtype == "input" and terminal is not None:
                await terminal.write(str(message.get("data") or ""))
            elif mtype == "resize" and terminal is not None:
                await terminal.resize(int(message.get("cols") or 100), int(message.get("rows") or 30))
            elif mtype == "stop" and terminal is not None:
                await terminal.close()
                terminal = None
                await send({"type": "stopped"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.debug("terminal ws closed: %s", exc)
    finally:
        if terminal is not None:
            with contextlib.suppress(Exception):
                await terminal.close()


# ---------------------------------------------------------------------------
# Optional: serve the built frontend from the same port
# ---------------------------------------------------------------------------
_FRONTEND_DIST = ORBIT_DIR / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    from fastapi.staticfiles import StaticFiles

    app.mount("/app", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")


@app.get("/")
async def root() -> JSONResponse:
    return JSONResponse(
        {
            "name": "Orbit",
            "status": "running",
            "docs": "/docs",
            "api": "/api/health",
            "frontend": "http://localhost:5173"
            if not _FRONTEND_DIST.is_dir()
            else "/app/index.html",
        }
    )
