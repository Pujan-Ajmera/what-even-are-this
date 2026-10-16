"""Multi-session manager: runs several agents in parallel.

Each run is an ``asyncio.Task`` with its own history, cancel event and status.
A shared :class:`FileLockRegistry` (see ``services.workspace``) stops two
sessions from writing the same file at the same moment.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from .. import db
from ..models import EventType
from ..services.events import bus
from ..tools import registry  # noqa: F401  (ensures tools are registered)
from .loop import AgentRun


@dataclass
class RunHandle:
    session_id: str
    task: asyncio.Task[Any]
    cancel_event: asyncio.Event
    goal: str = ""
    model: str = ""
    status: str = "running"
    current_task: str = ""
    last_action: str = ""
    step: int = 0
    started_at: float = field(default_factory=time.time)

    def snapshot(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "goal": self.goal,
            "model": self.model,
            "status": self.status,
            "current_task": self.current_task,
            "last_action": self.last_action,
            "step": self.step,
            "started_at": self.started_at,
            "running": not self.task.done(),
        }


class SessionManager:
    def __init__(self) -> None:
        self._runs: dict[str, RunHandle] = {}
        self._lock = asyncio.Lock()
        self._observer_registered = False

    def _ensure_observer(self) -> None:
        if not self._observer_registered:
            bus.observers.append(self._on_event)
            self._observer_registered = True

    # -- event bookkeeping (powers the Manager view cards) -------------------
    def _on_event(self, event: dict[str, Any]) -> None:
        session_id = event.get("session_id")
        if not session_id:
            return
        handle = self._runs.get(session_id)
        if handle is None:
            return
        etype = event.get("type")
        data = event.get("data") or {}
        if etype == EventType.STEP:
            handle.step = int(data.get("step") or handle.step)
        elif etype == EventType.TOOL_CALL:
            handle.last_action = f"{data.get('tool')}"
            handle.status = "running"
        elif etype == EventType.APPROVAL_REQUEST:
            handle.status = "waiting"
            handle.last_action = str(data.get("reason") or data.get("action") or "waiting for approval")
        elif etype == EventType.APPROVAL_RESULT:
            handle.status = "running"
        elif etype == EventType.QUESTION:
            handle.status = "waiting"
            handle.last_action = "question for the user"
        elif etype == EventType.COMMAND_OUTPUT and data.get("phase") == "start":
            handle.last_action = f"run: {data.get('command')}"
        elif etype == EventType.SESSION_UPDATE:
            status = str(data.get("status") or "")
            if status:
                handle.status = status
            if data.get("last_action"):
                handle.last_action = str(data["last_action"])
            if data.get("current_task"):
                handle.current_task = str(data["current_task"])
        elif etype == EventType.DONE:
            handle.status = str(data.get("status") or "done")

    # -- lifecycle ----------------------------------------------------------
    async def start(
        self,
        session: dict[str, Any],
        goal: str,
        *,
        continue_run: bool = False,
        replace: bool = False,
    ) -> RunHandle:
        self._ensure_observer()
        session_id = session["id"]
        async with self._lock:
            existing = self._runs.get(session_id)
            if existing and not existing.task.done():
                if not replace:
                    return existing
                existing.cancel_event.set()
            cancel_event = asyncio.Event()
            run = AgentRun(session, goal, cancel_event=cancel_event, continue_run=continue_run)
            task = asyncio.create_task(self._runner(run), name=f"orbit-run-{session_id}")
            handle = RunHandle(
                session_id=session_id,
                task=task,
                cancel_event=cancel_event,
                goal=goal,
                model=run.model,
                current_task=goal,
                status="running",
            )
            self._runs[session_id] = handle
        handle.task.add_done_callback(lambda t, sid=session_id: self._cleanup(sid, t))
        return handle

    async def _runner(self, run: AgentRun) -> dict[str, Any]:
        try:
            return await run.start()
        except asyncio.CancelledError:
            bus.emit(EventType.SESSION_UPDATE, run.session_id, status="stopped")
            raise
        except Exception as exc:  # noqa: BLE001 - the run must never kill the server
            bus.emit(EventType.ERROR, run.session_id, message=f"Run crashed: {type(exc).__name__}: {exc}")
            bus.emit(EventType.DONE, run.session_id, status="failed", summary=str(exc))
            db.update_session(run.session_id, status="failed")
            return {"status": "failed", "reason": str(exc)}

    def _cleanup(self, session_id: str, task: asyncio.Task[Any]) -> None:
        handle = self._runs.get(session_id)
        if handle is None or handle.task is not task:
            return
        if task.cancelled():
            handle.status = "stopped"
        else:
            exc = task.exception()
            if exc is not None:
                handle.status = "failed"
        # Keep the handle around briefly so the Manager view can show the final
        # state, then drop it.
        asyncio.get_event_loop().call_later(60, lambda: self._runs.pop(session_id, None))

    # -- control ------------------------------------------------------------
    def cancel(self, session_id: str) -> bool:
        handle = self._runs.get(session_id)
        if handle is None or handle.task.done():
            return False
        handle.cancel_event.set()
        handle.status = "stopped"
        bus.emit(EventType.SESSION_UPDATE, session_id, status="stopped")
        return True

    async def cancel_and_wait(self, session_id: str, timeout: float = 10.0) -> bool:
        handle = self._runs.get(session_id)
        if handle is None:
            return False
        handle.cancel_event.set()
        try:
            await asyncio.wait_for(asyncio.shield(handle.task), timeout=timeout)
        except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
            if not handle.task.done():
                handle.task.cancel()
        return True

    def is_running(self, session_id: str) -> bool:
        handle = self._runs.get(session_id)
        return bool(handle and not handle.task.done())

    def get(self, session_id: str) -> RunHandle | None:
        return self._runs.get(session_id)

    def active(self) -> list[dict[str, Any]]:
        return [h.snapshot() for h in self._runs.values()]

    def stats(self) -> dict[str, int]:
        running = sum(1 for h in self._runs.values() if not h.task.done())
        return {"active": len(self._runs), "running": running}

    async def shutdown(self) -> None:
        for handle in list(self._runs.values()):
            handle.cancel_event.set()
        tasks = [h.task for h in self._runs.values() if not h.task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._runs.clear()


manager = SessionManager()
