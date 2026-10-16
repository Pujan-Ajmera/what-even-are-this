"""Miscellaneous tools: ask_user and save_memory."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..services.events import EventType
from ..safety.approvals import approvals
from .registry import ToolContext, ToolSpec, registry

MEMORY_NAME = "memory.md"


def memory_path(ctx: ToolContext) -> Any:
    path = ctx.guard.root / ".orbit" / MEMORY_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


async def ask_user(
    ctx: ToolContext,
    question: str,
    options: Any = None,
) -> dict[str, Any]:
    opts = [str(o) for o in options] if isinstance(options, list) else []

    def _on_create(request_id: str, payload: dict[str, Any]) -> None:
        ctx.emit_event(EventType.QUESTION, request_id=request_id, **payload)

    request_id, answer = await approvals.ask(ctx.session_id, question, opts, on_create=_on_create)
    if not answer:
        return {
            "ok": False,
            "cancelled": True,
            "error": "The user did not answer (the run was stopped).",
        }
    return {"ok": True, "question": question, "answer": answer, "request_id": request_id}


async def save_memory(ctx: ToolContext, note: str) -> dict[str, Any]:
    note = (note or "").strip()
    if not note:
        return {"ok": False, "error": "note must not be empty"}
    path = memory_path(ctx)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = "" if path.exists() else "# Orbit memory\n\nNotes the agent saved for future sessions.\n"
    with path.open("a", encoding="utf-8") as fh:
        if header:
            fh.write(header)
        fh.write(f"\n## {stamp}\n- {note}\n")
    ctx.emit_event(EventType.INFO, message=f"Saved to memory: {note[:120]}")
    ctx.emit_event(EventType.ARTIFACT_UPDATE, name=MEMORY_NAME, content=path.read_text(encoding="utf-8"))
    return {"ok": True, "message": "Note saved to .orbit/memory.md", "note": note}


def register() -> None:
    registry.register(
        ToolSpec(
            name="ask_user",
            description=(
                "Ask the user a question and pause until they answer. Use it only when you are genuinely "
                "blocked by a decision you cannot make from the workspace."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "The question to ask."},
                    "options": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional suggested answers.",
                    },
                },
                "required": ["question"],
            },
            handler=ask_user,
        )
    )
    registry.register(
        ToolSpec(
            name="save_memory",
            description=(
                "Save a durable note about this workspace (conventions, gotchas, useful commands). "
                "It is loaded automatically in future sessions."
            ),
            parameters={
                "type": "object",
                "properties": {"note": {"type": "string", "description": "One concise note."}},
                "required": ["note"],
            },
            handler=save_memory,
        )
    )


register()
