"""Tool registry: JSON schemas, argument validation and dispatch.

Every tool is an async function taking a :class:`ToolContext` plus keyword
arguments and returning a JSON-serialisable dict. The registry also owns the
shared "mutate a file" helper so that *every* file change goes through the same
approval + checkpoint + event pipeline.
"""

from __future__ import annotations

import asyncio
import functools
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .. import db
from ..config import get_config
from ..safety.approvals import (
    ACTION_DELETE,
    ACTION_EDIT,
    ACTION_WRITE,
    approvals,
)
from ..safety.path_guard import PathEscapeError, PathGuard
from ..services import artifacts as artifacts_svc
from ..services import checkpoints
from ..services.events import EventType

EmitFn = Callable[..., None]

# Actions -> (db kind, risk label)
MUTATION_ACTIONS = {
    ACTION_WRITE: "write",
    ACTION_EDIT: "edit",
    ACTION_DELETE: "delete",
}


@dataclass
class ToolContext:
    """Everything a tool needs to do its job safely."""

    session_id: str
    guard: PathGuard
    emit: EmitFn
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    approval_mode: str = "auto_edits"
    mode: str = "normal"
    step: int = 0
    workspace: str = ""
    state: dict[str, Any] = field(default_factory=dict)

    def next_step(self) -> int:
        self.step += 1
        return self.step

    def emit_event(self, event_type: str, **data: Any) -> None:
        try:
            self.emit(event_type, self.session_id, **data)
        except Exception:
            pass

    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Awaitable[dict[str, Any]]]
    mutating: bool = False
    action: str = ""  # approval action name for mutating tools

    def ollama_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


# ---------------------------------------------------------------------------
# JSON-schema-lite validation (keeps small models honest with short errors)
# ---------------------------------------------------------------------------
_TYPE_CHECKS: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def validate_args(schema: dict[str, Any], args: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(args, dict):
        return ["arguments must be a JSON object"]
    props: dict[str, Any] = schema.get("properties", {}) or {}
    required: list[str] = schema.get("required", []) or []

    for key in required:
        if key not in args or args[key] is None:
            errors.append(f"missing required argument: {key}")

    for key, value in args.items():
        if key.startswith("__"):
            continue
        spec = props.get(key)
        if spec is None:
            # Unknown keys are tolerated (small models add noise) but reported
            # so the model can learn the correct shape.
            errors.append(f"unknown argument: {key}")
            continue
        if value is None:
            continue
        expected = spec.get("type")
        if isinstance(expected, list):
            allowed = tuple(t for t in expected if t in _TYPE_CHECKS)
            checks = tuple(c for t in allowed for c in _TYPE_CHECKS[t])
        else:
            checks = _TYPE_CHECKS.get(str(expected), ())
        if checks:
            if expected == "integer" and isinstance(value, bool):
                errors.append(f"argument '{key}' must be an integer")
                continue
            if not isinstance(value, checks):
                errors.append(
                    f"argument '{key}' must be {expected}, got {type(value).__name__}"
                )
                continue
        if "enum" in spec and value not in spec["enum"]:
            errors.append(f"argument '{key}' must be one of {spec['enum']}")
    return errors


def guarded(handler: Callable[..., Awaitable[dict[str, Any]]]) -> Callable[..., Awaitable[dict[str, Any]]]:
    """Wrap a tool handler so filesystem/safety exceptions become model-visible errors."""

    @functools.wraps(handler)
    async def wrapper(ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        try:
            return await handler(ctx, **kwargs)
        except PathEscapeError as exc:
            return {"ok": False, "error": f"Path rejected: {exc}"}
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError, PermissionError, OSError) as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    return wrapper


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        spec.handler = guarded(spec.handler)
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def all_specs(self) -> list[ToolSpec]:
        return [self._tools[n] for n in self.names()]

    def enabled_names(self) -> list[str]:
        cfg = get_config()
        return [n for n in self.names() if cfg.tool_enabled(n)]

    def schemas(self) -> list[dict[str, Any]]:
        return [self._tools[n].ollama_schema() for n in self.enabled_names()]

    def schemas_for(self, names: list[str]) -> list[dict[str, Any]]:
        return [self._tools[n].ollama_schema() for n in names if n in self._tools]

    def validate(self, name: str, args: dict[str, Any]) -> list[str]:
        spec = self._tools.get(name)
        if spec is None:
            return [f"unknown tool: {name}"]
        return validate_args(spec.parameters, args)

    async def dispatch(self, name: str, args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown tool '{name}'. Available tools: {', '.join(self.names())}"}
        if not get_config().tool_enabled(name):
            return {"ok": False, "error": f"Tool '{name}' is disabled in settings."}
        clean = {k: v for k, v in args.items() if not k.startswith("__")}
        try:
            return await spec.handler(ctx, **clean)
        except TypeError as exc:
            return {"ok": False, "error": f"Bad arguments for {name}: {exc}"}
        except Exception as exc:  # noqa: BLE001 - surfaced to the model
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


registry = ToolRegistry()


# ---------------------------------------------------------------------------
# Shared mutation pipeline
# ---------------------------------------------------------------------------
async def commit_change(
    ctx: ToolContext,
    action: str,
    rel_path: str,
    *,
    before: str | None,
    after: str | None,
    apply_fn: Callable[[], None],
    description: str = "",
) -> dict[str, Any]:
    """Approve (if needed), snapshot, apply, record and broadcast one change."""
    key = approvals.always_key(action, "")
    needs_approval = approvals.should_ask(ctx.approval_mode, action) and not approvals.has_always(
        ctx.session_id, key
    )

    added, removed = checkpoints.diff_stats(before, after)
    diff = checkpoints.unified_diff(before, after, rel_path)

    if needs_approval:
        payload = {
            "action": action,
            "path": rel_path,
            "diff": diff[:20000],
            "added": added,
            "removed": removed,
            "description": description,
            "reason": _reason_for(action, rel_path),
        }

        def _on_create(request_id: str, _payload: dict[str, Any]) -> None:
            ctx.emit_event(EventType.APPROVAL_REQUEST, request_id=request_id, **payload)

        result = await approvals.request(
            ctx.session_id,
            action,
            payload,
            always_key=key,
            on_create=_on_create,
        )
        ctx.emit_event(
            EventType.APPROVAL_RESULT,
            action=action,
            path=rel_path,
            decision=result.get("decision"),
            comment=result.get("comment"),
        )
        if result.get("decision") not in ("approve", "approve_always"):
            comment = result.get("comment") or ""
            return {
                "ok": False,
                "rejected": True,
                "error": f"The user rejected the {action} for '{rel_path}'."
                + (f" Comment: {comment}" if comment else ""),
                "path": rel_path,
                "diff": diff[:4000],
            }

    step = ctx.next_step()
    try:
        snapshot_rel = checkpoints.snapshot_file(ctx.guard, ctx.session_id, step, rel_path)
    except Exception:
        snapshot_rel = ""

    try:
        apply_fn()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Failed to apply change: {type(exc).__name__}: {exc}"}

    change_id = db.add_change(
        ctx.session_id,
        step,
        rel_path,
        MUTATION_ACTIONS.get(action, action),
        before,
        after,
        added,
        removed,
        snapshot_rel,
    )
    ctx.emit_event(
        EventType.CHECKPOINT,
        step=step,
        path=rel_path,
        kind=MUTATION_ACTIONS.get(action, action),
        change_id=change_id,
        added=added,
        removed=removed,
    )
    ctx.emit_event(EventType.FILE_CHANGED, path=rel_path, content=after, deleted=after is None)

    return {
        "ok": True,
        "path": rel_path,
        "action": action,
        "added_lines": added,
        "removed_lines": removed,
        "change_id": change_id,
        "diff": diff[:8000],
        "message": f"{description or action} applied to {rel_path} (+{added}/-{removed})",
    }


def _reason_for(action: str, rel_path: str) -> str:
    if action == ACTION_DELETE:
        return f"Delete {rel_path}"
    if action == ACTION_WRITE:
        return f"Write {rel_path}"
    return f"Edit {rel_path}"


# Accessors used by the agent loop for the shared artifact helpers.
def task_list_path(ctx: ToolContext) -> str:
    return f".orbit/artifacts/{ctx.session_id}/{artifacts_svc.TASK_LIST}"
