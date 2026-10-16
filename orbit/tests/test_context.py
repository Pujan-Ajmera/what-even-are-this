"""Token budgeting, truncation and summarisation."""

from __future__ import annotations

from backend.agent import context as ctxmod


def test_estimate_tokens() -> None:
    assert ctxmod.estimate_tokens("") == 0
    assert ctxmod.estimate_tokens("abcd") == 1
    assert ctxmod.estimate_tokens("a" * 400) == 100


def test_truncate_text_keeps_head_and_tail() -> None:
    text = "\n".join(f"line {i}" for i in range(1, 501))
    truncated, was_truncated = ctxmod.truncate_text(text, 400)
    assert was_truncated
    assert "line 1" in truncated
    assert "line 500" in truncated
    assert "truncated" in truncated
    assert len(truncated) < len(text)


def test_truncate_text_noop_when_small() -> None:
    text = "short"
    out, was_truncated = ctxmod.truncate_text(text, 100)
    assert out == text
    assert not was_truncated


def test_truncation_marker_reports_line_count() -> None:
    text = "\n".join(str(i) for i in range(1000))
    out, _ = ctxmod.truncate_text(text, 1000)
    assert "[truncated" in out
    assert "lines]" in out


def test_messages_tokens_counts_tool_calls() -> None:
    plain = [{"role": "user", "content": "x" * 400}]
    with_calls = [
        {
            "role": "assistant",
            "content": "x" * 400,
            "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "a" * 200}}}],
        }
    ]
    assert ctxmod.messages_tokens(with_calls) > ctxmod.messages_tokens(plain)


async def test_fit_context_truncates_big_tool_results() -> None:
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "tool", "content": "y" * 50_000},
        {"role": "user", "content": "hello"},
    ]
    fitted, info = await ctxmod.fit_context(messages, num_ctx=8192, tool_char_limit=2000)
    assert info["truncated_tool_results"] == 1
    tool_msg = next(m for m in fitted if m["role"] == "tool")
    assert len(tool_msg["content"]) < 4000
    assert "truncated" in tool_msg["content"]


async def test_fit_context_summarizes_when_over_budget() -> None:
    calls: list[str] = []

    async def fake_summarize(transcript: str) -> str:
        calls.append(transcript)
        return "SUMMARY: we did things."

    messages = [{"role": "system", "content": "sys"}]
    for i in range(40):
        messages.append({"role": "user", "content": f"question {i} " + "z" * 500})
        messages.append({"role": "assistant", "content": f"answer {i} " + "z" * 500})

    fitted, info = await ctxmod.fit_context(
        messages,
        num_ctx=4096,
        tool_char_limit=2000,
        summarize_fn=fake_summarize,
        summarize_at_ratio=0.5,
    )
    assert info["summarized"] is True
    assert calls, "the summariser should have been called"
    assert any("SUMMARY OF EARLIER WORK" in (m.get("content") or "") for m in fitted)
    assert info["estimate"] <= info["budget"]


async def test_fit_context_without_summarizer_still_fits() -> None:
    messages = [{"role": "system", "content": "sys"}]
    for i in range(60):
        messages.append({"role": "user", "content": f"m{i} " + "q" * 400})
    fitted, info = await ctxmod.fit_context(messages, num_ctx=2048, summarize_fn=None)
    assert info["estimate"] <= info["budget"]
    assert info["dropped_messages"] > 0


async def test_fit_context_never_drops_the_system_prompt() -> None:
    messages = [{"role": "system", "content": "IMPORTANT RULES"}, {"role": "user", "content": "q" * 100_000}]
    fitted, _info = await ctxmod.fit_context(messages, num_ctx=1024)
    assert any(m.get("content") == "IMPORTANT RULES" for m in fitted)


async def test_summarize_older_turns_falls_back_when_model_returns_nothing() -> None:
    async def empty(_: str) -> str:
        return ""

    messages = [{"role": "system", "content": "s"}] + [
        {"role": "user", "content": f"turn {i}"} for i in range(20)
    ]
    out, changed = await ctxmod.summarize_older_turns(messages, summarize_fn=empty, keep_recent=4)
    assert changed
    assert any("mechanically" in (m.get("content") or "") for m in out)


def test_build_workspace_summary_lists_entries(guard) -> None:
    summary = ctxmod.build_workspace_summary(guard)
    assert "src/" in summary
    assert "app.py" in summary or "README.md" in summary


def test_build_workspace_summary_hides_ignored_dirs(guard, workspace) -> None:
    (workspace / "node_modules").mkdir()
    (workspace / "__pycache__").mkdir()
    summary = ctxmod.build_workspace_summary(guard)
    assert "node_modules" not in summary
    assert "__pycache__" not in summary


def test_build_workspace_summary_detects_project_type(tmp_path) -> None:
    ws = tmp_path / "proj"
    ws.mkdir()
    (ws / "package.json").write_text("{}", encoding="utf-8")
    from backend.safety.path_guard import PathGuard

    summary = ctxmod.build_workspace_summary(PathGuard(ws))
    assert "package.json" in summary
