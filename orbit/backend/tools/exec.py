"""run_command: executes a shell command inside the workspace, streams output
live to the UI, and returns stdout/stderr/exit code. Killable and time-boxed.
"""

from __future__ import annotations

import asyncio
import shlex
from typing import Any

from ..config import get_config
from ..safety.approvals import ACTION_COMMAND, approvals
from ..safety.blocklist import screen_command
from ..services.events import EventType
from ..services.runner import run_command as run_shell
from .registry import ToolContext, ToolSpec, guarded, registry

DEFAULT_TIMEOUT = 60.0
MAX_TIMEOUT = 600.0


def _shorten(command: str, limit: int = 120) -> str:
    command = command.strip().splitlines()[0] if command.strip() else ""
    return command if len(command) <= limit else command[: limit - 1] + "\u2026"


@guarded
async def run_command(
    ctx: ToolContext,
    command: str,
    timeout: float | None = None,
    cwd: str | None = None,
) -> dict[str, Any]:
    cfg = get_config()
    if not command or not command.strip():
        return {"ok": False, "error": "command must not be empty"}

    verdict = screen_command(
        command,
        ctx.guard,
        allow_commands=cfg.yaml.safety.allow_commands,
        deny_commands=cfg.yaml.safety.deny_commands,
        blocked_patterns=cfg.yaml.safety.blocked_patterns,
    )
    if verdict.hard_blocked:
        ctx.emit_event(EventType.ERROR, message=verdict.reason, scope="safety")
        return {
            "ok": False,
            "blocked": True,
            "error": (
                f"Command refused by the hard safety blocklist: {verdict.reason}. "
                "This command cannot be run, even with approval. Choose a safer approach."
            ),
            "command": command,
        }
    if verdict.denied_by_policy:
        return {
            "ok": False,
            "blocked": True,
            "error": f"Command refused by policy: {verdict.reason}",
            "command": command,
        }

    try:
        seconds = float(timeout) if timeout else DEFAULT_TIMEOUT
    except (TypeError, ValueError):
        seconds = DEFAULT_TIMEOUT
    seconds = max(1.0, min(seconds, MAX_TIMEOUT))

    needs_approval = approvals.should_ask(ctx.approval_mode, ACTION_COMMAND) and not approvals.has_always(
        ctx.session_id, approvals.always_key(ACTION_COMMAND, command)
    )
    if needs_approval:
        payload = {
            "action": ACTION_COMMAND,
            "command": command,
            "cwd": ctx.workspace,
            "timeout": seconds,
            "notes": verdict.notes,
            "risk": verdict.risk,
            "reason": f"Run command: {_shorten(command)}",
            "diff": "",
        }

        def _on_create(request_id: str, _payload: dict[str, Any]) -> None:
            ctx.emit_event(EventType.APPROVAL_REQUEST, request_id=request_id, **payload)

        decision = await approvals.request(
            ctx.session_id,
            ACTION_COMMAND,
            payload,
            always_key=approvals.always_key(ACTION_COMMAND, command),
            on_create=_on_create,
        )
        ctx.emit_event(
            EventType.APPROVAL_RESULT,
            action=ACTION_COMMAND,
            command=command,
            decision=decision.get("decision"),
            comment=decision.get("comment"),
        )
        if decision.get("decision") not in ("approve", "approve_always"):
            return {
                "ok": False,
                "rejected": True,
                "error": "The user rejected this command." + (
                    f" Comment: {decision.get('comment')}" if decision.get("comment") else ""
                ),
                "command": command,
            }

    workdir = ctx.guard.root
    if cwd:
        workdir = ctx.guard.resolve(cwd)

    ctx.emit_event(
        EventType.COMMAND_OUTPUT,
        phase="start",
        command=command,
        cwd=str(workdir),
        timeout=seconds,
    )

    async def on_output(text: str, stream: str) -> None:
        ctx.emit_event(EventType.COMMAND_OUTPUT, phase="chunk", command=command, stream=stream, text=text)

    result = await run_shell(
        command,
        workdir,
        on_output=on_output,
        timeout=seconds,
        cancel_event=ctx.cancel_event,
    )
    payload_out = result.to_tool_payload()
    ctx.emit_event(EventType.COMMAND_OUTPUT, phase="end", **payload_out)

    if result.cancelled:
        return {
            "ok": False,
            "cancelled": True,
            "error": "The command was cancelled.",
            **payload_out,
        }
    if result.timed_out:
        return {
            "ok": False,
            "error": f"Command timed out after {seconds:.0f}s and was killed. Consider a background process or a longer timeout.",
            **payload_out,
        }
    payload_out["message"] = (
        f"Command finished with exit code {result.exit_code} in {result.duration:.1f}s"
    )
    return payload_out


def register() -> None:
    registry.register(
        ToolSpec(
            name="run_command",
            description=(
                "Run a shell command in the workspace and get its output. Use it to install, build, run "
                "tests and verify your work. Output streams live to the user. Default timeout 60s."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": f"Shell command. On this machine the shell is {_shell_hint()}."},
                    "timeout": {"type": "number", "description": "Seconds before the command is killed (default 60, max 600)."},
                    "cwd": {"type": "string", "description": "Optional working directory relative to the workspace."},
                },
                "required": ["command"],
            },
            handler=run_command,
        )
    )


def _shell_hint() -> str:
    import os

    return "cmd.exe (Windows)" if os.name == "nt" else "sh/bash (POSIX)"


register()
