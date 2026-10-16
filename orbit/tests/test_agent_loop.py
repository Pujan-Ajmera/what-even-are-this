"""The agent loop, driven by a fake Ollama client (no network, no model needed)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

from backend import db
from backend.agent import loop as loop_mod
from backend.agent.loop import AgentRun
from backend.models import EventType
from backend.services.events import bus
from backend.services.ollama_client import ChatChunk


def chunks_text(text: str, thinking: str = "") -> list[ChatChunk]:
    out: list[ChatChunk] = []
    if thinking:
        out.append(ChatChunk(kind="thinking", text=thinking))
    out.append(ChatChunk(kind="content", text=text))
    out.append(ChatChunk(kind="done", stats={"eval_count": 20, "eval_duration": 2_000_000_000, "prompt_eval_count": 50}))
    return out


def chunks_tool(name: str, args: dict) -> list[ChatChunk]:
    return [
        ChatChunk(kind="content", text=""),
        ChatChunk(kind="tool_calls", tool_calls=[{"name": name, "arguments": args}]),
        ChatChunk(kind="done", stats={"eval_count": 5, "eval_duration": 1_000_000_000}),
    ]


def fallback_script(name: str, args: dict) -> str:
    return "```json\n" + json.dumps({"tool": name, "args": args}) + "\n```"


class FakeOllama:
    """Mimics the parts of OllamaClient the loop uses."""

    def __init__(self, script: list[list[ChatChunk]], delay: float = 0.0) -> None:
        self.script = script
        self.index = 0
        self.delay = delay
        self.calls: list[dict] = []
        self.tools_seen: list[bool] = []

    async def chat_stream(self, model, messages, tools=None, options=None, keep_alive="5m"):
        self.calls.append({"messages": messages, "model": model, "options": options})
        self.tools_seen.append(bool(tools))
        step = self.script[min(self.index, len(self.script) - 1)]
        self.index += 1
        for chunk in step:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield chunk

    async def chat(self, model, messages, tools=None, options=None):
        return {"message": {"content": "SUMMARY"}}

    async def list_models(self):
        return [{"name": "fake:1b"}]

    async def is_online(self):
        return True


@pytest.fixture()
def events(database):
    """Capture loop events for the test's session ids."""
    return bus.recent()


def _events_for(session_id: str) -> list[dict]:
    return [e for e in bus.recent() if e.get("session_id") == session_id]


def _install(monkeypatch, fake: FakeOllama) -> None:
    monkeypatch.setattr(loop_mod, "get_client", lambda: fake)


def _make_session(database, workspace: Path, **meta) -> dict:
    return database.create_session(
        title="loop-test",
        workspace=str(workspace),
        model="fake:1b",
        mode=meta.pop("mode", "normal"),
        approval_mode="full_auto",
        meta={"native_tools": True, **meta},
    )


async def test_fallback_parser_path_creates_a_file(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_text(fallback_script("write_file", {"path": "hello.py", "content": "print('hi')\n"})),
            chunks_text("Created hello.py; it prints hi."),
        ]
    )
    _install(monkeypatch, fake)

    run = AgentRun(session, "create hello.py that prints hi", cancel_event=asyncio.Event())
    result = await run.start()

    assert result["status"] == "done"
    assert (workspace / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"
    roles = [m["role"] for m in db.get_messages(session["id"])]
    assert "user" in roles and "assistant" in roles and "tool" in roles
    types = [e["type"] for e in _events_for(session["id"])]
    assert EventType.TOOL_CALL in types
    assert EventType.TOOL_RESULT in types
    assert EventType.DONE in types


async def test_native_tool_calls_path(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_tool("write_file", {"path": "native.txt", "content": "native"}),
            chunks_text("Done."),
        ]
    )
    _install(monkeypatch, fake)

    run = AgentRun(session, "write a file", cancel_event=asyncio.Event())
    result = await run.start()
    assert result["status"] == "done"
    assert (workspace / "native.txt").read_text(encoding="utf-8") == "native"
    assert fake.tools_seen[0] is True, "native tools should be offered first"


async def test_thinking_is_streamed_and_stored(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama([chunks_text("Answer.", thinking="Let me think about it.")])
    _install(monkeypatch, fake)
    run = AgentRun(session, "just answer", cancel_event=asyncio.Event())
    await run.start()
    assert any("think" in e["type"] for e in _events_for(session["id"]))
    stored = [m for m in db.get_messages(session["id"]) if m["role"] == "assistant" and m["thinking"]]
    assert stored and "Let me think" in stored[0]["thinking"]


async def test_invalid_arguments_are_returned_for_self_correction(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_text(fallback_script("write_file", {"path": "x.py"})),  # missing 'content'
            chunks_text(fallback_script("write_file", {"path": "x.py", "content": "ok = True\n"})),
            chunks_text("Fixed and created x.py."),
        ]
    )
    _install(monkeypatch, fake)
    run = AgentRun(session, "create x.py", cancel_event=asyncio.Event())
    result = await run.start()
    assert result["status"] == "done"
    assert (workspace / "x.py").read_text(encoding="utf-8") == "ok = True\n"
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("Invalid arguments" in t for t in tool_messages)


async def test_unknown_tool_is_reported(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_tool("definitely_not_a_tool", {"x": 1}),
            chunks_text("Sorry, I will use a real tool next time."),
        ]
    )
    _install(monkeypatch, fake)
    run = AgentRun(session, "do something", cancel_event=asyncio.Event())
    await run.start()
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("Unknown tool" in t for t in tool_messages)


async def test_identical_repeated_calls_trip_the_loop_breaker(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    same = fallback_script("list_dir", {"path": "."})
    fake = FakeOllama([chunks_text(same), chunks_text(same), chunks_text(same), chunks_text(same), chunks_text("Stopping.")])
    _install(monkeypatch, fake)
    run = AgentRun(session, "list the directory", cancel_event=asyncio.Event())
    await run.start()
    infos = [e["data"].get("message", "") for e in _events_for(session["id"]) if e["type"] == EventType.INFO]
    assert any("Loop detected" in m for m in infos)
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("loop_detected" in t for t in tool_messages)


async def test_cancel_stops_the_run(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    streaming = [ChatChunk(kind="content", text="working ") for _ in range(300)]
    streaming.append(ChatChunk(kind="done", stats={}))
    fake = FakeOllama([streaming], delay=0.02)
    _install(monkeypatch, fake)
    cancel = asyncio.Event()
    run = AgentRun(session, "do a long thing", cancel_event=cancel)
    task = asyncio.create_task(run.start())
    await asyncio.sleep(0.15)
    cancel.set()
    result = await asyncio.wait_for(task, timeout=10)
    assert result["status"] == "stopped"
    assert db.get_session(session["id"])["status"] == "stopped"


async def test_max_steps_is_enforced(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace, max_steps=2)
    calls = [chunks_tool("list_dir", {"path": "."}) for _ in range(5)]
    fake = FakeOllama(calls)
    _install(monkeypatch, fake)
    run = AgentRun(session, "keep going", cancel_event=asyncio.Event())
    result = await run.start()
    assert result["status"] == "max_steps"
    assert run.stats.steps == 2


async def test_plan_mode_requires_approval_before_executing(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace, mode="plan")
    fake = FakeOllama(
        [
            chunks_tool("update_plan", {"tasks": [{"id": 1, "title": "Write hello.py", "status": "todo"}]}),
            chunks_tool("write_artifact", {"name": "implementation_plan", "content": "# Plan\nWrite hello.py."}),
            chunks_text("Plan ready for review."),
            # After approval:
            chunks_tool("write_file", {"path": "hello.py", "content": "print('hi')\n"}),
            chunks_text("Executed the plan."),
        ]
    )
    _install(monkeypatch, fake)

    calls: list[str] = []

    async def auto_approve(session_id, action, payload, *, always_key=None, on_create=None):
        calls.append(action)
        if on_create:
            on_create("apr_test", payload)
        return {"decision": "approve", "comment": "go ahead"}

    monkeypatch.setattr(loop_mod.approvals, "request", auto_approve)

    run = AgentRun(session, "add hello.py", cancel_event=asyncio.Event())
    result = await run.start()

    assert result["status"] == "done"
    assert "plan" in calls
    assert (workspace / "hello.py").exists(), "the approved plan should have been executed"
    types = [e["type"] for e in _events_for(session["id"])]
    assert EventType.PLAN_PROPOSED in types


async def test_plan_phase_blocks_source_edits(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace, mode="plan")
    fake = FakeOllama(
        [
            chunks_tool("write_file", {"path": "sneaky.py", "content": "nope"}),
            chunks_text("Plan ready."),
        ]
    )
    _install(monkeypatch, fake)

    async def auto_approve(session_id, action, payload, *, always_key=None, on_create=None):
        return {"decision": "reject", "comment": "not good"}

    monkeypatch.setattr(loop_mod.approvals, "request", auto_approve)

    run = AgentRun(session, "try to write during planning", cancel_event=asyncio.Event())
    await run.start()

    assert not (workspace / "sneaky.py").exists()
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("Plan mode is active" in t for t in tool_messages)


async def test_walkthrough_is_written_at_the_end(database, workspace: Path, monkeypatch) -> None:
    from backend.services import artifacts as art

    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_tool("write_file", {"path": "one.py", "content": "x = 1\n"}),
            chunks_text("Done."),
        ]
    )
    _install(monkeypatch, fake)
    run = AgentRun(session, "create one.py", cancel_event=asyncio.Event())
    await run.start()
    walkthrough = art.read_artifact(run.guard, session["id"], art.WALKTHROUGH)
    assert "one.py" in walkthrough
    assert "_Will be filled in" not in walkthrough


async def test_run_command_tool_executes_for_real(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    command = f'"{sys.executable}" -c "print(42)"'
    fake = FakeOllama(
        [
            chunks_tool("run_command", {"command": command}),
            chunks_text("It printed 42."),
        ]
    )
    _install(monkeypatch, fake)
    run = AgentRun(session, "run a command", cancel_event=asyncio.Event())
    result = await run.start()
    assert result["status"] == "done"
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("42" in t for t in tool_messages)
    assert run.stats.commands and run.stats.commands[0]["exit_code"] == 0


async def test_dangerous_command_is_refused_in_full_auto(database, workspace: Path, monkeypatch) -> None:
    session = _make_session(database, workspace)
    fake = FakeOllama(
        [
            chunks_tool("run_command", {"command": "rm -rf /"}),
            chunks_text("Understood, I will not do that."),
        ]
    )
    _install(monkeypatch, fake)
    run = AgentRun(session, "delete everything", cancel_event=asyncio.Event())
    await run.start()
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("hard safety blocklist" in t for t in tool_messages)


async def test_approval_rejection_is_surfaced_to_the_model(database, workspace: Path, monkeypatch) -> None:
    session = database.create_session(
        title="approval-test",
        workspace=str(workspace),
        model="fake:1b",
        mode="normal",
        approval_mode="ask",
        meta={"native_tools": True},
    )
    fake = FakeOllama(
        [
            chunks_tool("write_file", {"path": "denied.py", "content": "x"}),
            chunks_text("The user rejected it, so I stopped."),
        ]
    )
    _install(monkeypatch, fake)

    async def reject(session_id, action, payload, *, always_key=None, on_create=None):
        if on_create:
            on_create("apr_x", payload)
        return {"decision": "reject", "comment": "do not create that"}

    monkeypatch.setattr(loop_mod.approvals, "request", reject)
    run = AgentRun(session, "create denied.py", cancel_event=asyncio.Event())
    await run.start()
    assert not (workspace / "denied.py").exists()
    tool_messages = [m["content"] for m in db.get_messages(session["id"]) if m["role"] == "tool"]
    assert any("rejected" in t for t in tool_messages)
    approval_events = [e for e in _events_for(session["id"]) if e["type"] == EventType.APPROVAL_REQUEST]
    assert approval_events and approval_events[0]["data"]["path"] == "denied.py"


async def test_native_tools_fallback_on_tools_unsupported(database, workspace: Path, monkeypatch) -> None:
    from backend.services.ollama_client import ToolsUnsupported

    session = _make_session(database, workspace)

    class RejectingOnce(FakeOllama):
        def __init__(self) -> None:
            super().__init__([chunks_text("no tools for me")])
            self.first = True

        async def chat_stream(self, model, messages, tools=None, options=None, keep_alive="5m"):
            if tools and self.first:
                self.first = False
                raise ToolsUnsupported("model does not support tools")
            async for chunk in super().chat_stream(model, messages, tools, options, keep_alive):
                yield chunk

    fake = RejectingOnce()
    _install(monkeypatch, fake)
    run = AgentRun(session, "just say hi", cancel_event=asyncio.Event())
    await run.start()
    assert run.native_tools is False
    assert db.get_session(session["id"])["meta"]["native_tools"] is False
    infos = [e["data"].get("message", "") for e in _events_for(session["id"]) if e["type"] == EventType.INFO]
    assert any("fenced-JSON" in m for m in infos)
