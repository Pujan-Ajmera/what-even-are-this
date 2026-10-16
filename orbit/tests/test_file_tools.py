"""edit_file uniqueness semantics and the whole mutation pipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend import db
from backend.tools import files as files_tool
from backend.tools.registry import ToolContext, validate_args


async def test_write_then_edit_roundtrip(tool_ctx: ToolContext, workspace: Path) -> None:
    result = await files_tool.write_file(tool_ctx, path="new.txt", content="line1\nline2\nline3\n")
    assert result["ok"], result
    assert (workspace / "new.txt").read_text(encoding="utf-8") == "line1\nline2\nline3\n"

    result = await files_tool.edit_file(tool_ctx, path="new.txt", old_text="line2", new_text="LINE-TWO")
    assert result["ok"], result
    assert result["occurrences"] == 1
    assert (workspace / "new.txt").read_text(encoding="utf-8") == "line1\nLINE-TWO\nline3\n"


async def test_edit_file_errors_when_text_missing(tool_ctx: ToolContext) -> None:
    result = await files_tool.edit_file(tool_ctx, path="src/app.py", old_text="does-not-exist", new_text="x")
    assert result["ok"] is False
    assert "not found" in result["error"]


async def test_edit_file_errors_when_ambiguous(tool_ctx: ToolContext) -> None:
    await files_tool.write_file(tool_ctx, path="dup.txt", content="same\nsame\n")
    result = await files_tool.edit_file(tool_ctx, path="dup.txt", old_text="same", new_text="other")
    assert result["ok"] is False
    assert "2 times" in result["error"]
    assert "replace_all" in result["error"]


async def test_edit_file_replace_all(tool_ctx: ToolContext, workspace: Path) -> None:
    await files_tool.write_file(tool_ctx, path="dup.txt", content="same\nsame\n")
    result = await files_tool.edit_file(tool_ctx, path="dup.txt", old_text="same", new_text="other", replace_all=True)
    assert result["ok"], result
    assert (workspace / "dup.txt").read_text(encoding="utf-8") == "other\nother\n"


async def test_edit_file_missing_file_suggests_write(tool_ctx: ToolContext) -> None:
    result = await files_tool.edit_file(tool_ctx, path="ghost.txt", old_text="a", new_text="b")
    assert result["ok"] is False
    assert "write_file" in result["error"]


async def test_edit_file_rejects_identical_text(tool_ctx: ToolContext) -> None:
    result = await files_tool.edit_file(tool_ctx, path="src/app.py", old_text="hello", new_text="hello")
    assert result["ok"] is False


async def test_whitespace_mismatch_gives_a_hint(tool_ctx: ToolContext) -> None:
    result = await files_tool.edit_file(tool_ctx, path="src/app.py", old_text="  print('hello')  ", new_text="x")
    assert result["ok"] is False
    assert "whitespace" in result["error"] or "indentation" in result["error"]


async def test_delete_file_records_a_change(tool_ctx: ToolContext, session: dict, workspace: Path) -> None:
    result = await files_tool.delete_file(tool_ctx, path="README.md")
    assert result["ok"], result
    assert not (workspace / "README.md").exists()
    changes = db.list_changes(session["id"])
    assert any(c["path"] == "README.md" and c["kind"] == "delete" for c in changes)


async def test_mutations_are_path_guarded(tool_ctx: ToolContext) -> None:
    result = await files_tool.write_file(tool_ctx, path="../escaped.txt", content="nope")
    assert result["ok"] is False
    assert "escapes" in result["error"].lower() or "Path escapes" in result["error"]


async def test_path_guard_error_surfaces_for_reads(tool_ctx: ToolContext) -> None:
    result = await files_tool.read_file(tool_ctx, path="../../etc/passwd")
    assert result["ok"] is False


async def test_read_file_line_range_and_truncation(tool_ctx: ToolContext) -> None:
    content = "\n".join(f"line {i}" for i in range(1, 101))
    await files_tool.write_file(tool_ctx, path="big.txt", content=content)
    result = await files_tool.read_file(tool_ctx, path="big.txt", start_line=10, end_line=12)
    assert result["ok"]
    assert result["content"] == "line 10\nline 11\nline 12"
    assert result["total_lines"] == 100
    assert result["truncated"] is True


async def test_read_file_truncates_huge_content(tool_ctx: ToolContext) -> None:
    await files_tool.write_file(tool_ctx, path="huge.txt", content="x" * 200_000)
    result = await files_tool.read_file(tool_ctx, path="huge.txt")
    assert result["ok"]
    assert result["truncated"] is True
    assert "truncated" in result["numbered"]


async def test_search_files_finds_matches(tool_ctx: ToolContext) -> None:
    await files_tool.write_file(tool_ctx, path="a.py", content="TODO: fix\nprint(1)\n")
    result = await files_tool.search_files(tool_ctx, pattern="TODO", include="*.py")
    assert result["ok"]
    assert result["count"] >= 1
    assert "a.py:1" in result["matches"]


async def test_search_files_invalid_regex_is_reported(tool_ctx: ToolContext) -> None:
    result = await files_tool.search_files(tool_ctx, pattern="([")
    assert result["ok"] is False
    assert "Invalid regex" in result["error"]


async def test_find_files(tool_ctx: ToolContext) -> None:
    result = await files_tool.find_files(tool_ctx, glob="*.py")
    assert result["ok"]
    assert any(f.endswith("app.py") for f in result["files"])


async def test_list_dir_ignores_node_modules(tool_ctx: ToolContext, workspace: Path) -> None:
    (workspace / "node_modules").mkdir()
    (workspace / "node_modules" / "junk.js").write_text("x", encoding="utf-8")
    result = await files_tool.list_dir(tool_ctx, path=".")
    names = [e["name"] for e in result["entries"]]
    assert "node_modules" not in names
    assert "src" in names


def test_validate_args_reports_missing_and_wrong_types() -> None:
    schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}, "n": {"type": "integer"}},
        "required": ["path"],
    }
    assert validate_args(schema, {"path": "a"}) == []
    errors = validate_args(schema, {"n": "not-an-int"})
    assert any("missing required" in e for e in errors)
    assert any("must be integer" in e for e in errors)
    assert any("unknown argument" in e for e in validate_args(schema, {"bogus": 1}))


def test_validate_args_enum_and_bool_vs_int() -> None:
    schema = {"type": "object", "properties": {"mode": {"type": "string", "enum": ["a", "b"]}}}
    assert validate_args(schema, {"mode": "a"}) == []
    assert any("one of" in e for e in validate_args(schema, {"mode": "c"}))

    schema_int = {"type": "object", "properties": {"n": {"type": "integer"}}}
    # bool is a subclass of int in Python; the validator must not accept it.
    assert validate_args(schema_int, {"n": True})


@pytest.mark.parametrize("bad", ["", "   "])
async def test_write_file_rejects_empty_path(tool_ctx: ToolContext, bad: str) -> None:
    result = await files_tool.write_file(tool_ctx, path=bad, content="x")
    assert result["ok"] is False
