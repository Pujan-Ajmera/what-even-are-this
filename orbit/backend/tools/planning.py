"""Planning tools that maintain the Markdown artifacts under
``<workspace>/.orbit/artifacts/<session_id>/``.

These writes are metadata (they live in ``.orbit``), so they bypass the approval
pipeline but still emit live UI events.
"""

from __future__ import annotations

from typing import Any

from ..services import artifacts as art
from ..services.events import EventType
from .registry import ToolContext, ToolSpec, registry


def _normalise_tasks(raw: Any) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return tasks
    for idx, item in enumerate(raw, start=1):
        if isinstance(item, str):
            tasks.append({"id": idx, "title": item, "status": "todo"})
            continue
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("task") or item.get("description") or "").strip()
        if not title:
            continue
        status = str(item.get("status") or "todo").lower().strip()
        if status in ("completed", "complete", "finished"):
            status = "done"
        if status in ("in-progress", "in progress", "doing", "active"):
            status = "in_progress"
        if status not in ("todo", "in_progress", "done", "blocked"):
            status = "todo"
        tasks.append({"id": item.get("id", idx), "title": title, "status": status})
    return tasks


async def update_plan(ctx: ToolContext, tasks: Any = None, goal: str = "") -> dict[str, Any]:
    normalised = _normalise_tasks(tasks)
    if not normalised:
        return {
            "ok": False,
            "error": "tasks must be a non-empty array of {title, status} objects",
        }
    content = art.update_task_list(ctx.guard, ctx.session_id, normalised, goal)
    ctx.state["tasks"] = normalised
    ctx.emit_event(EventType.PLAN_UPDATE, tasks=normalised, content=content)
    ctx.emit_event(EventType.ARTIFACT_UPDATE, name=art.TASK_LIST, content=content)
    done = sum(1 for t in normalised if t["status"] == "done")
    return {
        "ok": True,
        "tasks": normalised,
        "message": f"Task list updated ({done}/{len(normalised)} done).",
    }


async def mark_task(ctx: ToolContext, id: Any, status: str) -> dict[str, Any]:
    try:
        content, tasks = art.mark_task(ctx.guard, ctx.session_id, id, status)
    except ValueError as exc:
        existing = art.parse_task_list(art.read_artifact(ctx.guard, ctx.session_id, art.TASK_LIST))
        ids = [t["id"] for t in existing]
        return {"ok": False, "error": f"{exc}. Known ids: {ids}"}
    ctx.state["tasks"] = tasks
    ctx.emit_event(EventType.PLAN_UPDATE, tasks=tasks, content=content)
    ctx.emit_event(EventType.ARTIFACT_UPDATE, name=art.TASK_LIST, content=content)
    done = sum(1 for t in tasks if t["status"] == "done")
    return {
        "ok": True,
        "tasks": tasks,
        "message": f"Task {id} marked {status}. Progress {done}/{len(tasks)}.",
    }


async def write_artifact(ctx: ToolContext, name: str, content: str) -> dict[str, Any]:
    written = art.write_artifact(ctx.guard, ctx.session_id, name, content)
    ctx.emit_event(EventType.ARTIFACT_UPDATE, name=written, content=content)
    return {"ok": True, "name": written, "bytes": len(content), "message": f"Wrote artifact {written}"}


async def read_artifact(ctx: ToolContext, name: str) -> dict[str, Any]:
    content = art.read_artifact(ctx.guard, ctx.session_id, name)
    if not content:
        return {"ok": False, "error": f"Artifact '{name}' does not exist yet."}
    return {"ok": True, "name": name, "content": content}


def register() -> None:
    registry.register(
        ToolSpec(
            name="update_plan",
            description=(
                "Create or replace the task list shown to the user as a progress panel. Call this first "
                "for any multi-step goal, then mark_task as you go."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "tasks": {
                        "type": "array",
                        "description": "Ordered list of tasks.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": ["integer", "string"], "description": "Stable task id."},
                                "title": {"type": "string", "description": "Short imperative description."},
                                "status": {
                                    "type": "string",
                                    "enum": ["todo", "in_progress", "done", "blocked"],
                                },
                            },
                            "required": ["title"],
                        },
                    },
                    "goal": {"type": "string", "description": "Optional restatement of the goal."},
                },
                "required": ["tasks"],
            },
            handler=update_plan,
        )
    )
    registry.register(
        ToolSpec(
            name="mark_task",
            description="Update the status of one task in the task list (todo / in_progress / done / blocked).",
            parameters={
                "type": "object",
                "properties": {
                    "id": {"type": ["integer", "string"], "description": "Task id from update_plan."},
                    "status": {"type": "string", "enum": ["todo", "in_progress", "done", "blocked"]},
                },
                "required": ["id", "status"],
            },
            handler=mark_task,
        )
    )
    registry.register(
        ToolSpec(
            name="write_artifact",
            description=(
                "Write a Markdown artifact. Canonical names: 'implementation_plan' and 'walkthrough'. "
                "The plan is rendered for the user before execution; the walkthrough summarises the work."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Artifact name, e.g. 'implementation_plan'."},
                    "content": {"type": "string", "description": "Full Markdown content."},
                },
                "required": ["name", "content"],
            },
            handler=write_artifact,
        )
    )
    registry.register(
        ToolSpec(
            name="read_artifact",
            description="Read back an artifact you or a previous step wrote.",
            parameters={
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Artifact name."}},
                "required": ["name"],
            },
            handler=read_artifact,
        )
    )


register()
