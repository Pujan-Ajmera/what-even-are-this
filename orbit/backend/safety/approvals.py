"""Human-in-the-loop approvals.

The agent calls :meth:`ApprovalManager.request` and awaits a decision. The
frontend answers over the WebSocket, which calls :meth:`resolve`. Decisions can
be remembered per session with the "approve always" button.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

# Actions that can be gated.
ACTION_WRITE = "write_file"
ACTION_EDIT = "edit_file"
ACTION_DELETE = "delete_file"
ACTION_COMMAND = "run_command"
ACTION_PLAN = "plan"

EDIT_ACTIONS = {ACTION_WRITE, ACTION_EDIT, ACTION_DELETE}


@dataclass
class PendingApproval:
    request_id: str
    session_id: str
    action: str
    always_key: str
    payload: dict[str, Any] = field(default_factory=dict)
    future: asyncio.Future = field(default_factory=lambda: asyncio.get_event_loop().create_future())
    result: dict[str, Any] | None = None


class ApprovalManager:
    """Tracks pending approval requests and per-session "always allow" grants."""

    def __init__(self) -> None:
        self._pending: dict[str, PendingApproval] = {}
        self._always: dict[str, set[str]] = {}
        self._questions: dict[str, asyncio.Future[str]] = {}
        self._question_payloads: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    # -- policy -------------------------------------------------------------
    @staticmethod
    def always_key(action: str, command: str = "") -> str:
        if action == ACTION_COMMAND:
            first = (command.strip().split() or [""])[0]
            return f"cmd:{first.lower()}"
        return action

    def should_ask(self, approval_mode: str, action: str) -> bool:
        """Decide whether an action needs human approval under the current mode."""
        if approval_mode == "full_auto":
            return False
        if approval_mode == "ask":
            return True
        # auto_edits: edits are free, commands and plans are gated.
        return action not in EDIT_ACTIONS

    def has_always(self, session_id: str, key: str) -> bool:
        return key in self._always.get(session_id, set())

    def grant_always(self, session_id: str, key: str) -> None:
        self._always.setdefault(session_id, set()).add(key)

    def clear_session(self, session_id: str) -> None:
        self._always.pop(session_id, None)
        for rid, pending in list(self._pending.items()):
            if pending.session_id == session_id:
                if not pending.future.done():
                    pending.future.set_result({"decision": "reject", "comment": "Session cancelled"})
                self._pending.pop(rid, None)
        for rid, future in list(self._questions.items()):
            if not future.done():
                future.set_result("")
            self._questions.pop(rid, None)

    # -- questions ----------------------------------------------------------
    async def ask(
        self,
        session_id: str,
        question: str,
        options: list[str] | None = None,
        on_create: "Callable[[str, dict[str, Any]], None] | None" = None,
    ) -> tuple[str, str]:
        """Pause the run and wait for the user to answer a question.

        Returns ``(request_id, answer)``. An empty answer means the run was
        cancelled while waiting.
        """
        request_id = f"q_{uuid.uuid4().hex[:12]}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future[str] = loop.create_future()
        self._questions[request_id] = future
        payload = {
            "session_id": session_id,
            "question": question,
            "options": options or [],
        }
        self._question_payloads[request_id] = payload
        if on_create is not None:
            try:
                on_create(request_id, payload)
            except Exception:
                pass
        try:
            answer = await future
        finally:
            self._questions.pop(request_id, None)
        return request_id, answer

    def submit_answer(self, request_id: str, answer: str) -> bool:
        future = self._questions.get(request_id)
        if not future or future.done():
            return False
        future.set_result(answer)
        return True

    def question_payload(self, request_id: str) -> dict[str, Any] | None:
        return self._question_payloads.get(request_id)

    # -- request / resolve --------------------------------------------------
    async def request(
        self,
        session_id: str,
        action: str,
        payload: dict[str, Any],
        *,
        always_key: str | None = None,
        on_create: "Callable[[str, dict[str, Any]], None] | None" = None,
    ) -> dict[str, Any]:
        """Create a pending approval and await the user's decision."""
        key = always_key or self.always_key(action, payload.get("command", ""))
        if self.has_always(session_id, key):
            return {"decision": "approve", "remembered": True}

        request_id = f"apr_{uuid.uuid4().hex[:12]}"
        loop = asyncio.get_running_loop()
        pending = PendingApproval(
            request_id=request_id,
            session_id=session_id,
            action=action,
            always_key=key,
            payload=payload,
            future=loop.create_future(),
        )
        async with self._lock:
            self._pending[request_id] = pending
        if on_create is not None:
            try:
                on_create(request_id, payload)
            except Exception:
                pass
        try:
            result = await pending.future
        finally:
            async with self._lock:
                self._pending.pop(request_id, None)
        if result.get("decision") == "approve_always":
            self.grant_always(session_id, key)
            self._also_settle_twins(session_id, key)
        return result

    def _also_settle_twins(self, session_id: str, key: str) -> None:
        for pending in list(self._pending.values()):
            if pending.session_id == session_id and pending.always_key == key:
                if not pending.future.done():
                    pending.future.set_result({"decision": "approve", "remembered": True})

    def resolve(self, request_id: str, decision: str, comment: str | None = None) -> bool:
        pending = self._pending.get(request_id)
        if not pending or pending.future.done():
            return False
        pending.result = {"decision": decision, "comment": comment}
        pending.future.set_result({"decision": decision, "comment": comment})
        return True

    def refuse_all(self, session_id: str) -> None:
        self.clear_session(session_id)

    @property
    def pending_count(self) -> int:
        return sum(1 for p in self._pending.values() if not p.future.done())


approvals = ApprovalManager()
