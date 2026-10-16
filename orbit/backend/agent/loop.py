"""The Orbit agent loop.

One :class:`AgentRun` drives one goal to completion:

    build messages -> stream the model -> execute tool calls -> repeat

Design notes for small (4B) models:
  * native Ollama tool calling is used when available, with automatic fallback
    to a fenced-JSON protocol parsed by :mod:`.tool_parser`;
  * arguments are validated against each tool's schema and errors are returned
    to the model so it can self-correct (max 2 retries per identical call);
  * repeated identical tool calls trip a loop breaker;
  * the context is budgeted and summarised before it overflows ``num_ctx``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator

from .. import db
from ..config import get_config
from ..models import EventType
from ..safety.approvals import approvals
from ..safety.path_guard import PathGuard
from ..services import artifacts as art
from ..services.events import bus
from ..services.ollama_client import (
    OllamaError,
    ToolsUnsupported,
    get_client,
    tokens_per_second,
)
from ..services.workspace import file_locks
from ..tools import registry
from ..tools.registry import ToolContext
from . import context as ctxmod
from . import prompts
from .tool_parser import parse_tool_calls, strip_tool_calls

MAX_ARG_RETRIES = 2
LOOP_TRIGGER = 3


@dataclass
class RunStats:
    steps: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    eval_tokens: int = 0
    started_at: float = field(default_factory=time.perf_counter)
    last_tps: float | None = None
    commands: list[dict[str, Any]] = field(default_factory=list)
    changed_files: set[str] = field(default_factory=set)

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self.started_at


async def _iter_with_cancel(gen: AsyncIterator[Any], cancel_event: asyncio.Event) -> AsyncIterator[Any]:
    """Iterate ``gen`` but stop promptly when ``cancel_event`` is set."""
    it = gen.__aiter__()
    try:
        while True:
            if cancel_event.is_set():
                return
            nxt = asyncio.ensure_future(it.__anext__())
            cancel = asyncio.ensure_future(cancel_event.wait())
            done, _pending = await asyncio.wait({nxt, cancel}, return_when=asyncio.FIRST_COMPLETED)
            if cancel in done and not nxt.done():
                nxt.cancel()
                with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
                    await nxt
                return
            cancel.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await cancel
            try:
                yield nxt.result()
            except StopAsyncIteration:
                return
    finally:
        with contextlib.suppress(Exception):
            await it.aclose()


def _read_optional_text(path: Path, limit: int) -> str:
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        pass
    return ""


def load_project_rules(guard: PathGuard) -> str:
    for name in ("AGENTS.md", ".orbit/rules.md", "rules.md", "ORBIT.md"):
        text = _read_optional_text(guard.root / name, 6000)
        if text.strip():
            return text
    return ""


def load_memory(guard: PathGuard) -> str:
    return _read_optional_text(guard.root / ".orbit" / "memory.md", 4000)


class AgentRun:
    """A single agent run against a single session."""

    def __init__(
        self,
        session: dict[str, Any],
        goal: str,
        *,
        cancel_event: asyncio.Event,
        continue_run: bool = False,
    ) -> None:
        self.session = session
        self.session_id = session["id"]
        self.goal = goal.strip()
        self.cancel_event = cancel_event
        self.continue_run = continue_run

        cfg = get_config()
        meta = session.get("meta") or {}
        self.workspace = session.get("workspace") or ""
        self.model = session.get("model") or cfg.default_model
        self.mode = session.get("mode") or cfg.yaml.agent.default_mode
        self.approval_mode = session.get("approval_mode") or cfg.yaml.agent.default_approval
        self.temperature = float(meta.get("temperature", cfg.temperature))
        self.num_ctx = int(meta.get("num_ctx", cfg.num_ctx))
        self.max_steps = int(meta.get("max_steps", cfg.max_steps))
        self.system_extra = str(meta.get("system_prompt_extra", cfg.settings.system_prompt_extra))
        self.native_tools = bool(meta.get("native_tools", True))

        self.guard = PathGuard(self.workspace)
        self.stats = RunStats()
        self.phase = "plan" if self.mode == "plan" and not continue_run else "execute"
        self.tool_ctx = ToolContext(
            session_id=self.session_id,
            guard=self.guard,
            emit=bus.emit,
            cancel_event=cancel_event,
            approval_mode=self.approval_mode,
            mode=self.mode,
            workspace=str(self.guard.root),
        )
        self._arg_errors: dict[str, int] = {}
        self._call_counts: dict[str, int] = {}
        self._context_info: dict[str, Any] = {}
        self._workspace_summary = ""
        self._stopped = False

    # -- helpers ------------------------------------------------------------
    def emit(self, event_type: str, **data: Any) -> None:
        bus.emit(event_type, self.session_id, **data)

    def _set_status(self, status: str, **extra: Any) -> None:
        db.update_session(self.session_id, status=status)
        self.emit(EventType.SESSION_UPDATE, status=status, **extra)

    def _known_tools(self) -> set[str]:
        return set(registry.enabled_names())

    def _build_system_prompt(self) -> str:
        if not self._workspace_summary:
            self._workspace_summary = ctxmod.build_workspace_summary(self.guard)
        schemas = registry.schemas()
        return prompts.build_system_prompt(
            str(self.guard.root),
            native_tools=self.native_tools,
            mode=self.mode,
            phase=self.phase,
            tool_legend="" if self.native_tools else prompts.tool_legend(registry.enabled_names(), schemas),
            rules_text=load_project_rules(self.guard),
            memory_text=load_memory(self.guard),
            workspace_summary=self._workspace_summary,
            settings_extra=self.system_extra,
        )

    def _history_messages(self) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": self._build_system_prompt()}]
        for row in db.get_messages(self.session_id):
            role = row["role"]
            content = row.get("content") or ""
            calls = row.get("tool_calls") or []
            if role == "assistant" and calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": [
                            {"function": {"name": c.get("name", ""), "arguments": c.get("arguments", {})}}
                            for c in calls
                        ],
                    }
                )
            elif role in ("user", "assistant", "tool", "system"):
                if content or role != "assistant":
                    messages.append({"role": role, "content": content})
        return messages

    async def _summarize(self, transcript: str) -> str:
        client = get_client()
        try:
            data = await client.chat(
                self.model,
                [
                    {"role": "system", "content": "You compress conversation history for a coding agent."},
                    {"role": "user", "content": transcript + "\n\n" + prompts.summarize_prompt(self.model)},
                ],
                options={"temperature": 0.1, "num_ctx": min(self.num_ctx, 4096)},
            )
            return str((data.get("message") or {}).get("content", ""))
        except Exception:
            return ""

    async def _prepare_messages(self) -> list[dict[str, Any]]:
        messages = self._history_messages()
        cfg = get_config()
        fitted, info = await ctxmod.fit_context(
            messages,
            num_ctx=self.num_ctx,
            tool_char_limit=cfg.yaml.agent.tool_result_char_limit,
            summarize_fn=self._summarize,
            summarize_at_ratio=cfg.yaml.agent.summarize_at_ratio,
        )
        self._context_info = info
        return fitted

    # -- model call ---------------------------------------------------------
    async def _call_model(self) -> dict[str, Any]:
        """Stream one model response. Returns text/thinking/tool_calls/stats."""
        client = get_client()
        messages = await self._prepare_messages()
        options = {"temperature": self.temperature, "num_ctx": self.num_ctx}
        tools = registry.schemas() if self.native_tools else None

        self.emit(
            EventType.CONTEXT_INFO,
            **{
                "approximate_tokens": self._context_info.get("estimate", 0),
                "num_ctx": self.num_ctx,
                "summarized": self._context_info.get("summarized", False),
                "dropped_messages": self._context_info.get("dropped_messages", 0),
            },
        )

        content_parts: list[str] = []
        thinking_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        stats: dict[str, Any] = {}
        started = time.perf_counter()

        try:
            stream = client.chat_stream(self.model, messages, tools=tools, options=options)
            async for chunk in _iter_with_cancel(stream, self.cancel_event):
                if chunk.kind == "content":
                    content_parts.append(chunk.text)
                    self.emit(EventType.TOKEN, text=chunk.text)
                elif chunk.kind == "thinking":
                    thinking_parts.append(chunk.text)
                    self.emit(EventType.THINKING, text=chunk.text)
                elif chunk.kind == "tool_calls" and chunk.tool_calls:
                    tool_calls.extend(chunk.tool_calls)
                elif chunk.kind == "done":
                    stats = chunk.stats or {}
        except ToolsUnsupported:
            if self.native_tools:
                self.native_tools = False
                meta = dict(self.session.get("meta") or {})
                meta["native_tools"] = False
                db.update_session(self.session_id, meta=meta)
                self.session["meta"] = meta
                self.emit(
                    EventType.INFO,
                    message=(
                        f"{self.model} rejected the native tool API. Switching to the fenced-JSON "
                        "tool protocol for this session."
                    ),
                )
                return await self._call_model()
            raise
        except OllamaError as exc:
            return {"error": str(exc), "content": "", "thinking": "", "tool_calls": [], "stats": {}}

        elapsed = time.perf_counter() - started
        tps = tokens_per_second(stats)
        if tps is not None:
            self.stats.last_tps = tps
        self.stats.eval_tokens += int(stats.get("eval_count") or 0)
        self.stats.prompt_tokens += int(stats.get("prompt_eval_count") or 0)
        self.emit(
            EventType.USAGE,
            elapsed_ms=int(elapsed * 1000),
            tokens_per_second=tps,
            eval_count=stats.get("eval_count"),
            prompt_eval_count=stats.get("prompt_eval_count"),
            step=self.stats.steps,
            model=self.model,
        )
        return {
            "content": "".join(content_parts),
            "thinking": "".join(thinking_parts),
            "tool_calls": tool_calls,
            "stats": stats,
            "error": "",
        }

    # -- tool execution -----------------------------------------------------
    def _check_loop(self, name: str, args: dict[str, Any]) -> bool:
        key = f"{name}:{json.dumps(args, sort_keys=True, default=str)}"
        self._call_counts[key] = self._call_counts.get(key, 0) + 1
        return self._call_counts[key] < LOOP_TRIGGER

    async def _execute_tool(self, call: dict[str, Any], call_id: str) -> dict[str, Any]:
        name = (call.get("name") or "").strip()
        args = call.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}

        self.emit(EventType.TOOL_CALL, id=call_id, tool=name, args=args, step=self.stats.steps)

        if self.phase == "plan" and self.mode == "plan":
            spec = registry.get(name)
            if spec is not None and spec.mutating:
                result = {"ok": False, "error": prompts.PLAN_PHASE_BLOCKED}
                self.emit(EventType.TOOL_RESULT, id=call_id, tool=name, ok=False, result=result)
                return result

        if registry.get(name) is None:
            result = {
                "ok": False,
                "error": (
                    f"Unknown tool '{name}'. Available tools: {', '.join(registry.enabled_names())}"
                ),
            }
            self.emit(EventType.TOOL_RESULT, id=call_id, tool=name, ok=False, result=result)
            return result

        errors = registry.validate(name, args)
        hard_errors = [e for e in errors if not e.startswith("unknown argument")]
        if hard_errors:
            signature = f"{name}:{json.dumps(args, sort_keys=True, default=str)}"
            self._arg_errors[signature] = self._arg_errors.get(signature, 0) + 1
            hint = f" (attempt {self._arg_errors[signature]} of {MAX_ARG_RETRIES + 1})"
            if self._arg_errors[signature] > MAX_ARG_RETRIES:
                result = {
                    "ok": False,
                    "error": (
                        f"Invalid arguments for '{name}' after {MAX_ARG_RETRIES + 1} attempts: "
                        + "; ".join(hard_errors)
                        + ". Stop retrying this call and try a different approach."
                    ),
                }
            else:
                result = {
                    "ok": False,
                    "error": (
                        f"Invalid arguments for '{name}': "
                        + "; ".join(hard_errors)
                        + ". Fix the arguments and call it again." + hint
                    ),
                }
            self.emit(EventType.TOOL_RESULT, id=call_id, tool=name, ok=False, result=result)
            return result

        if not self._check_loop(name, args):
            result = {
                "ok": False,
                "error": (
                    f"You have called {name} with these exact arguments {LOOP_TRIGGER} times. "
                    "That is a loop. Change your approach: try a different tool or different arguments, "
                    "or stop and explain what is blocking you."
                ),
                "loop_detected": True,
            }
            self.emit(EventType.INFO, message=f"Loop detected: {name} called with identical arguments")
            self.emit(EventType.TOOL_RESULT, id=call_id, tool=name, ok=False, result=result)
            return result

        spec = registry.get(name)
        mutating = bool(spec and spec.mutating)
        path_arg = str(args.get("path") or args.get("new_path") or "")
        started = time.perf_counter()
        if mutating and path_arg:
            try:
                resolved = self.guard.resolve(path_arg)
            except Exception:
                resolved = None
            if resolved is not None:
                async with file_locks.acquire(resolved):
                    result = await registry.dispatch(name, args, self.tool_ctx)
            else:
                result = await registry.dispatch(name, args, self.tool_ctx)
        else:
            result = await registry.dispatch(name, args, self.tool_ctx)

        duration = time.perf_counter() - started
        self.stats.tool_calls += 1
        if name == "run_command" and isinstance(result, dict):
            self.stats.commands.append(
                {
                    "command": str(args.get("command", ""))[:200],
                    "exit_code": result.get("exit_code"),
                    "ok": bool(result.get("ok")),
                }
            )
        if mutating and isinstance(result, dict) and result.get("ok") and result.get("path"):
            self.stats.changed_files.add(str(result["path"]))
        if isinstance(result, dict) and result.get("ok") and name == "run_command":
            self.stats.changed_files.update(self._detect_touched_files())

        self.emit(
            EventType.TOOL_RESULT,
            id=call_id,
            tool=name,
            ok=bool(result.get("ok", True)) if isinstance(result, dict) else True,
            result=_trim_result(result),
            duration_ms=int(duration * 1000),
        )
        return result

    def _detect_touched_files(self) -> set[str]:
        # Files the session has changed, used for the final walkthrough.
        try:
            return {c["path"] for c in db.list_changes(self.session_id) if not c["reverted"]}
        except Exception:
            return set()

    # -- plan approval ------------------------------------------------------
    async def _propose_plan(self) -> bool:
        plan = art.read_artifact(self.guard, self.session_id, art.PLAN)
        tasks = art.parse_task_list(art.read_artifact(self.guard, self.session_id, art.TASK_LIST))
        self.emit(EventType.PLAN_PROPOSED, content=plan, tasks=tasks)
        self._set_status("waiting")
        payload = {"action": "plan", "plan": plan, "tasks": tasks, "reason": "Review the implementation plan"}

        def _on_create(request_id: str, _payload: dict[str, Any]) -> None:
            self.emit(EventType.APPROVAL_REQUEST, request_id=request_id, **payload)

        result = await approvals.request(
            self.session_id,
            "plan",
            payload,
            always_key=f"plan:{self.stats.steps}:{time.time()}",
            on_create=_on_create,
        )
        self.emit(
            EventType.APPROVAL_RESULT,
            action="plan",
            decision=result.get("decision"),
            comment=result.get("comment"),
        )
        self._set_status("running")
        approved = result.get("decision") in ("approve", "approve_always")
        comment = (result.get("comment") or "").strip()
        if approved:
            note = "The user approved the plan. Execute it now."
            if comment:
                note += f" Additional instructions from the user: {comment}"
            db.add_message(self.session_id, "user", note)
        else:
            db.add_message(
                self.session_id,
                "user",
                "The user did NOT approve the plan. Revise it."
                + (f" Their comment: {comment}" if comment else " Ask what to change if unclear."),
            )
        return approved

    # -- finalisation -------------------------------------------------------
    def _auto_walkthrough(self) -> str:
        changes = [c for c in db.list_changes(self.session_id) if not c["reverted"]]
        lines = ["# Walkthrough", "", f"Goal: {self.goal}", "", "## What changed"]
        if changes:
            for change in changes:
                lines.append(f"- `{change['path']}` ({change['kind']}, +{change['added']}/-{change['removed']})")
        else:
            lines.append("- No files were modified.")
        lines += ["", "## Commands run"]
        if self.stats.commands:
            for cmd in self.stats.commands[-10:]:
                status = "ok" if cmd["ok"] else f"exit {cmd['exit_code']}"
                lines.append(f"- `{cmd['command']}` -> {status}")
        else:
            lines.append("- None.")
        lines += ["", "## How to verify"]
        if self.stats.commands:
            lines.append("- Re-run the commands listed above; they should succeed.")
        if changes:
            lines.append("- Review the diffs in the Changes tab and check the touched files.")
        if not changes and not self.stats.commands:
            lines.append("- Nothing was executed; ask for a follow-up if this was unexpected.")
        lines.append("")
        return "\n".join(lines)

    def _finalise_artifacts(self, status: str) -> None:
        if self.mode == "fast":
            return
        try:
            current = art.read_artifact(self.guard, self.session_id, art.WALKTHROUGH)
            placeholder = (not current.strip()) or ("_Will be filled in" in current) or len(current.strip()) < 40
            if placeholder:
                art.write_artifact(self.guard, self.session_id, art.WALKTHROUGH, self._auto_walkthrough())
                self.emit(
                    EventType.ARTIFACT_UPDATE,
                    name=art.WALKTHROUGH,
                    content=art.read_artifact(self.guard, self.session_id, art.WALKTHROUGH),
                )
            if status == "done":
                tasks = art.parse_task_list(art.read_artifact(self.guard, self.session_id, art.TASK_LIST))
                if tasks and any(t["status"] in ("in_progress",) for t in tasks):
                    for task in tasks:
                        if task["status"] == "in_progress":
                            task["status"] = "done"
                    content = art.update_task_list(self.guard, self.session_id, tasks)
                    self.emit(EventType.PLAN_UPDATE, tasks=tasks, content=content)
                    self.emit(EventType.ARTIFACT_UPDATE, name=art.TASK_LIST, content=content)
        except Exception:
            pass

    def _summary_text(self, status: str, reason: str) -> str:
        changes = len(self.stats.changed_files)
        bits = [f"steps={self.stats.steps}", f"tool_calls={self.stats.tool_calls}", f"files_changed={changes}"]
        if self.stats.last_tps:
            bits.append(f"last_tps={self.stats.last_tps}")
        base = {
            "done": "Run complete.",
            "stopped": "Run stopped by the user.",
            "failed": "Run failed.",
            "max_steps": "Stopped: reached the maximum number of steps.",
        }.get(status, "Run finished.")
        return f"{base} ({', '.join(bits)})" + (f" {reason}" if reason else "")

    # -- main ---------------------------------------------------------------
    async def start(self) -> dict[str, Any]:
        self.emit(
            EventType.STEP,
            step=0,
            phase=self.phase,
            message=f"Starting run ({self.mode} mode, {self.model})",
        )
        self.emit(EventType.SESSION_UPDATE, status="running", current_task=self.goal, model=self.model)
        self._set_status("running", current_task=self.goal)

        if not self.workspace:
            self.emit(EventType.ERROR, message="No workspace selected for this session.")
            self._set_status("failed")
            self.emit(EventType.DONE, status="failed", summary="No workspace selected.")
            return {"status": "failed"}

        if self.mode != "fast":
            art.ensure_scaffold(self.guard, self.session_id, self.goal)

        # Persist the goal, unless we are resuming after an approved plan.
        if not (self.continue_run and self.phase == "execute" and self.mode == "plan"):
            db.add_message(self.session_id, "user", self.goal)

        status = "done"
        reason = ""
        try:
            while self.stats.steps < self.max_steps:
                if self.cancel_event.is_set():
                    status = "stopped"
                    break
                self.stats.steps += 1
                self.emit(EventType.STEP, step=self.stats.steps, phase=self.phase, max_steps=self.max_steps)

                response = await self._call_model()
                if self.cancel_event.is_set():
                    status = "stopped"
                    break
                if response.get("error"):
                    self.emit(EventType.ERROR, message=response["error"])
                    db.add_message(self.session_id, "assistant", response["error"])
                    status = "failed"
                    reason = response["error"]
                    break

                raw_content: str = response["content"]
                thinking: str = response["thinking"]
                tool_calls: list[dict[str, Any]] = list(response["tool_calls"])

                if not tool_calls:
                    fallback = parse_tool_calls(raw_content, self._known_tools())
                    if fallback:
                        tool_calls = fallback
                        self.emit(
                            EventType.INFO,
                            message=f"Parsed {len(fallback)} tool call(s) from the model's text.",
                        )

                display = strip_tool_calls(raw_content) if tool_calls else raw_content
                db.add_message(
                    self.session_id,
                    "assistant",
                    raw_content,
                    thinking=thinking,
                    tool_calls=[{"name": c.get("name", ""), "arguments": c.get("arguments", {})} for c in tool_calls],
                )

                if not tool_calls:
                    if self.mode == "plan" and self.phase == "plan":
                        approved = await self._propose_plan()
                        if self.cancel_event.is_set():
                            status = "stopped"
                            break
                        if approved:
                            self.phase = "execute"
                            self.tool_ctx.state["phase"] = "execute"
                        continue
                    # Finished.
                    self.emit(EventType.DONE, status="done", summary=display.strip()[-2000:])
                    status = "done"
                    break

                step_results: list[str] = []
                for idx, call in enumerate(tool_calls):
                    if self.cancel_event.is_set():
                        break
                    call_id = f"call_{self.stats.steps}_{idx}"
                    result = await self._execute_tool(call, call_id)
                    text = json.dumps(result, ensure_ascii=False, default=str)
                    if len(text) > 12000:
                        text = ctxmod.truncate_text(text, 12000)[0]
                    db.add_message(self.session_id, "tool", text, tool_name=str(call.get("name", "")))
                    step_results.append(text)

                if self.cancel_event.is_set():
                    status = "stopped"
                    break
            else:
                status = "max_steps"
        except asyncio.CancelledError:
            status = "stopped"
            raise
        except Exception as exc:  # noqa: BLE001
            self.emit(EventType.ERROR, message=f"{type(exc).__name__}: {exc}")
            status = "failed"
            reason = str(exc)

        final_status = "done" if status == "done" else ("stopped" if status == "stopped" else "failed")
        if status == "max_steps":
            final_status = "done"
            self.emit(
                EventType.INFO,
                message=f"Reached the maximum of {self.max_steps} steps. Raise 'max steps' in Settings if needed.",
            )

        self._finalise_artifacts(final_status if status != "max_steps" else "stopped")
        summary = self._summary_text(status, reason)
        self._set_status(final_status, last_action=summary)
        self.emit(
            EventType.DONE,
            status=status if status != "max_steps" else "done",
            summary=summary,
            steps=self.stats.steps,
            tool_calls=self.stats.tool_calls,
            elapsed_seconds=round(self.stats.elapsed, 1),
            changed_files=sorted(self.stats.changed_files),
        )
        db.add_message(self.session_id, "assistant", f"[run {status}] {summary}")
        return {"status": status, "reason": reason}


def _trim_result(result: Any, limit: int = 6000) -> Any:
    """Keep UI payloads small while preserving the shape the model sees."""
    if not isinstance(result, dict):
        return result
    out: dict[str, Any] = {}
    for key, value in result.items():
        if isinstance(value, str) and len(value) > limit:
            out[key] = ctxmod.truncate_text(value, limit)[0]
        elif key == "screenshot":
            out[key] = "<screenshot attached>"
        elif key in ("numbered", "content") and isinstance(value, str) and len(value) > limit:
            out[key] = ctxmod.truncate_text(value, limit)[0]
        else:
            out[key] = value
    return out
