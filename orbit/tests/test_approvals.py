"""Approval policy and the ask/answer interaction."""

from __future__ import annotations

import asyncio

import pytest

from backend.safety.approvals import (
    ACTION_COMMAND,
    ACTION_DELETE,
    ACTION_EDIT,
    ACTION_WRITE,
    ApprovalManager,
)


def test_auto_edits_mode_gates_commands_only() -> None:
    mgr = ApprovalManager()
    assert mgr.should_ask("auto_edits", ACTION_WRITE) is False
    assert mgr.should_ask("auto_edits", ACTION_EDIT) is False
    assert mgr.should_ask("auto_edits", ACTION_DELETE) is False
    assert mgr.should_ask("auto_edits", ACTION_COMMAND) is True


def test_ask_every_time_mode_gates_everything() -> None:
    mgr = ApprovalManager()
    for action in (ACTION_WRITE, ACTION_EDIT, ACTION_DELETE, ACTION_COMMAND):
        assert mgr.should_ask("ask", action) is True


def test_full_auto_asks_nothing() -> None:
    mgr = ApprovalManager()
    for action in (ACTION_WRITE, ACTION_EDIT, ACTION_DELETE, ACTION_COMMAND):
        assert mgr.should_ask("full_auto", action) is False


async def test_request_resolve_roundtrip() -> None:
    mgr = ApprovalManager()
    created: list[str] = []

    async def requester() -> dict:
        return await mgr.request(
            "ses_1",
            ACTION_COMMAND,
            {"command": "pytest"},
            on_create=lambda rid, payload: created.append(rid),
        )

    task = asyncio.create_task(requester())
    await asyncio.sleep(0.05)
    assert created, "on_create must fire so the UI can render the prompt"
    assert mgr.pending_count == 1
    assert mgr.resolve(created[0], "approve", "ok") is True
    result = await task
    assert result["decision"] == "approve"


async def test_approve_always_is_remembered_per_command() -> None:
    mgr = ApprovalManager()

    async def requester() -> dict:
        return await mgr.request("ses_2", ACTION_COMMAND, {"command": "pytest -q"})

    task = asyncio.create_task(requester())
    await asyncio.sleep(0.05)
    rid = next(iter(mgr._pending))  # noqa: SLF001 - test introspects the queue
    mgr.resolve(rid, "approve_always")
    await task

    assert mgr.has_always("ses_2", "cmd:pytest")
    # A second call with the same command resolves without a prompt.
    second = await asyncio.wait_for(mgr.request("ses_2", ACTION_COMMAND, {"command": "pytest -q"}), timeout=1)
    assert second["decision"] == "approve"


async def test_reject_returns_reject() -> None:
    mgr = ApprovalManager()

    async def requester() -> dict:
        return await mgr.request("ses_3", ACTION_EDIT, {"path": "a.py"})

    task = asyncio.create_task(requester())
    await asyncio.sleep(0.05)
    rid = next(iter(mgr._pending))  # noqa: SLF001
    mgr.resolve(rid, "reject", "not now")
    result = await task
    assert result["decision"] == "reject"
    assert result["comment"] == "not now"


async def test_resolve_unknown_request_is_false() -> None:
    mgr = ApprovalManager()
    assert mgr.resolve("nope", "approve") is False


async def test_cancel_session_rejects_pending() -> None:
    mgr = ApprovalManager()

    async def requester() -> dict:
        return await mgr.request("ses_4", ACTION_WRITE, {"path": "a.py"})

    task = asyncio.create_task(requester())
    await asyncio.sleep(0.05)
    mgr.clear_session("ses_4")
    result = await asyncio.wait_for(task, timeout=1)
    assert result["decision"] == "reject"


async def test_ask_and_answer() -> None:
    mgr = ApprovalManager()
    created: list[str] = []

    async def questioner() -> tuple[str, str]:
        return await mgr.ask("ses_5", "Which framework?", ["flask", "fastapi"], on_create=lambda rid, p: created.append(rid))

    task = asyncio.create_task(questioner())
    await asyncio.sleep(0.05)
    assert created
    assert mgr.submit_answer(created[0], "fastapi") is True
    _rid, answer = await task
    assert answer == "fastapi"


async def test_cancelled_question_returns_empty() -> None:
    mgr = ApprovalManager()

    async def questioner() -> tuple[str, str]:
        return await mgr.ask("ses_6", "Which framework?")

    task = asyncio.create_task(questioner())
    await asyncio.sleep(0.05)
    mgr.clear_session("ses_6")
    _rid, answer = await asyncio.wait_for(task, timeout=1)
    assert answer == ""
