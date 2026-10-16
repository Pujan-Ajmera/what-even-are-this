"""Context budgeting for small models.

Everything here is deterministic and unit-testable *except*
:func:`summarize_older_turns`, which takes the summariser as a callback so tests
never hit the network.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Awaitable, Callable

from ..safety.path_guard import PathGuard
from ..services.workspace import is_ignored

CHARS_PER_TOKEN = 4
TRUNCATION_MARKER = "\n... [truncated {n} lines] ...\n"

SummarizeFn = Callable[[str], Awaitable[str]]


def estimate_tokens(text: str | None) -> int:
    if not text:
        return 0
    return max(1, len(text) // CHARS_PER_TOKEN)


def message_tokens(message: dict[str, Any]) -> int:
    total = estimate_tokens(message.get("content") or "")
    if message.get("tool_calls"):
        import json

        total += estimate_tokens(json.dumps(message["tool_calls"], default=str))
    total += 8  # per-message overhead
    if message.get("images"):
        total += 1500  # a rough allowance per image
    return total


def messages_tokens(messages: list[dict[str, Any]]) -> int:
    return sum(message_tokens(m) for m in messages)


def truncate_text(text: str, limit: int, keep_tail_ratio: float = 0.35) -> tuple[str, bool]:
    """Keep the head and the tail, replace the middle with a marker."""
    if not text or len(text) <= limit:
        return text, False
    lines = text.splitlines()
    removed_chars = len(text) - limit
    approx_lines_removed = max(1, int(removed_chars / max(1, len(text) // max(1, len(lines)))))
    head_budget = int(limit * (1 - keep_tail_ratio))
    tail_budget = limit - head_budget
    head = text[:head_budget]
    tail = text[-tail_budget:]
    marker = TRUNCATION_MARKER.format(n=approx_lines_removed)
    return head + marker + tail, True


def truncate_tool_result(text: str, limit: int) -> tuple[str, bool]:
    return truncate_text(text, limit)


def build_workspace_summary(guard: PathGuard, max_entries: int = 30) -> str:
    """A compact snapshot of the workspace for the system prompt."""
    root = guard.root
    lines: list[str] = []
    try:
        children = sorted(
            (p for p in root.iterdir() if not is_ignored(p.name)),
            key=lambda p: (p.is_file(), p.name.lower()),
        )
    except OSError:
        return ""
    top_dirs = [c for c in children if c.is_dir()]
    top_files = [c for c in children if c.is_file()]
    if top_dirs:
        names = [f"{d.name}/" for d in top_dirs[:max_entries]]
        lines.append("Directories: " + ", ".join(names) + (" ..." if len(top_dirs) > len(names) else ""))
    if top_files:
        names = [f.name for f in top_files[:max_entries]]
        lines.append("Files: " + ", ".join(names) + (" ..." if len(top_files) > len(names) else ""))
    if not lines:
        lines.append("(the workspace is empty)")

    counts: dict[str, int] = {}
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not is_ignored(d)]
        for name in filenames:
            if is_ignored(name):
                continue
            total += 1
            suffix = Path(name).suffix.lower() or "(none)"
            counts[suffix] = counts.get(suffix, 0) + 1
        if total > 5000:
            break
    if counts:
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:6]
        lines.append(f"{total} files total; most common: " + ", ".join(f"{k} x{v}" for k, v in top))

    # Project-type hints so the model knows how to build/run things.
    hints = []
    if (root / "package.json").exists():
        hints.append("Node project (package.json)")
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        hints.append("Python project")
    if (root / "Cargo.toml").exists():
        hints.append("Rust project")
    if (root / "go.mod").exists():
        hints.append("Go project")
    if (root / "index.html").exists():
        hints.append("has index.html")
    if hints:
        lines.append("Detected: " + "; ".join(hints))
    return "\n".join(lines)


def _older_split(messages: list[dict[str, Any]], keep_recent: int) -> tuple[list, list]:
    """Split into (system, older, recent) with recent kept verbatim."""
    system = [m for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    if len(rest) <= keep_recent:
        return system, [], rest
    return system, rest[:-keep_recent], rest[-keep_recent:]


async def summarize_older_turns(
    messages: list[dict[str, Any]],
    *,
    summarize_fn: SummarizeFn,
    keep_recent: int = 6,
) -> tuple[list[dict[str, Any]], bool]:
    """Replace the older half of the conversation with one summary message."""
    system, older, recent = _older_split(messages, keep_recent)
    if not older:
        return messages, False
    transcript_parts: list[str] = []
    for msg in older:
        role = msg.get("role", "?")
        content = (msg.get("content") or "").strip()
        if not content and msg.get("tool_calls"):
            content = f"[called tools: {', '.join(c['function']['name'] for c in msg['tool_calls'] if isinstance(c, dict) and c.get('function'))}]"
        if content:
            transcript_parts.append(f"{role}: {content[:2000]}")
    transcript = "\n".join(transcript_parts)[:16000]
    summary = ""
    try:
        summary = (await summarize_fn(transcript)).strip()
    except Exception:
        summary = ""
    if not summary:
        # Fall back to a mechanical summary so we never overflow silently.
        summary = "Earlier work (summarised mechanically): " + transcript[:1500]
    note = {
        "role": "system",
        "content": "SUMMARY OF EARLIER WORK (older turns were compressed to fit the context window):\n" + summary,
    }
    return system + [note] + recent, True


async def fit_context(
    messages: list[dict[str, Any]],
    *,
    num_ctx: int,
    reserve_tokens: int = 1024,
    tool_char_limit: int = 6000,
    summarize_fn: SummarizeFn | None = None,
    summarize_at_ratio: float = 0.75,
    keep_recent: int = 6,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Truncate tool results and summarise history until it fits ``num_ctx``."""
    budget = max(1024, int(num_ctx - reserve_tokens))

    # 1. Truncate oversized tool results (head + tail, never drop silently).
    trimmed = 0
    working: list[dict[str, Any]] = []
    for msg in messages:
        clone = dict(msg)
        content = clone.get("content")
        if isinstance(content, str) and clone.get("role") in ("tool", "user") and len(content) > tool_char_limit:
            clone["content"], _ = truncate_tool_result(content, tool_char_limit)
            trimmed += 1
        working.append(clone)

    info: dict[str, Any] = {
        "num_ctx": num_ctx,
        "budget": budget,
        "truncated_tool_results": trimmed,
        "summarized": False,
        "dropped_messages": 0,
        "estimate": messages_tokens(working),
    }

    # 2. Summarise the older turns while there is headroom to do so.
    if summarize_fn is not None and info["estimate"] > budget * summarize_at_ratio:
        working, summarized = await summarize_older_turns(working, summarize_fn=summarize_fn, keep_recent=keep_recent)
        info["summarized"] = summarized
        info["estimate"] = messages_tokens(working)

    # 3. Hard-drop the oldest non-system messages if we are still over budget.
    while info["estimate"] > budget and len(working) > 3:
        for idx, msg in enumerate(working):
            if msg.get("role") != "system":
                working.pop(idx)
                info["dropped_messages"] += 1
                break
        else:
            break
        info["estimate"] = messages_tokens(working)

    # 4. Absolute last resort: truncate the single largest message.
    if info["estimate"] > budget:
        biggest = max(range(len(working)), key=lambda i: len(str(working[i].get("content") or "")))
        content = str(working[biggest].get("content") or "")
        if content:
            working[biggest] = dict(working[biggest])
            working[biggest]["content"] = truncate_text(content, max(500, budget * CHARS_PER_TOKEN // 2))[0]
            info["estimate"] = messages_tokens(working)

    info["over_budget"] = info["estimate"] > budget
    return working, info
