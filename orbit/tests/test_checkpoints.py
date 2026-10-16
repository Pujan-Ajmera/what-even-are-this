"""Checkpoint snapshots, diffs and reverting."""

from __future__ import annotations

from pathlib import Path

from backend import db
from backend.services import checkpoints, revert
from backend.safety.path_guard import PathGuard
from backend.tools import files as files_tool
from backend.tools.registry import ToolContext


async def test_snapshot_holds_original_content(tool_ctx: ToolContext, session: dict, guard: PathGuard) -> None:
    await files_tool.write_file(tool_ctx, path="src/app.py", content="print('changed')\n")
    snapshot = checkpoints.snapshot_path(guard, session["id"], 1, "src/app.py")
    assert snapshot is not None
    assert snapshot.read_text(encoding="utf-8") == "print('hello')\n"

    manifest = checkpoints.checkpoints_root(guard, session["id"]) / "step_0001" / "manifest.json"
    assert manifest.is_file()
    assert "src/app.py" in manifest.read_text(encoding="utf-8")


async def test_new_file_has_no_snapshot(tool_ctx: ToolContext, session: dict, guard: PathGuard) -> None:
    await files_tool.write_file(tool_ctx, path="brand_new.txt", content="hi")
    assert checkpoints.snapshot_path(guard, session["id"], 1, "brand_new.txt") is None


def test_diff_stats_and_unified_diff() -> None:
    before = "a\nb\nc\n"
    after = "a\nB\nc\nd\n"
    added, removed = checkpoints.diff_stats(before, after)
    assert added == 2
    assert removed == 1
    diff = checkpoints.unified_diff(before, after, "f.txt")
    assert "-b" in diff and "+B" in diff and "+d" in diff

    assert checkpoints.diff_stats(None, "x\n") == (1, 0)
    assert checkpoints.diff_stats("x\n", None) == (0, 1)
    assert checkpoints.diff_stats("same\n", "same\n") == (0, 0)


async def test_revert_single_change(tool_ctx: ToolContext, session: dict, guard: PathGuard, workspace: Path) -> None:
    await files_tool.write_file(tool_ctx, path="src/app.py", content="print('one')\n")
    await files_tool.write_file(tool_ctx, path="src/app.py", content="print('two')\n")
    changes = db.list_changes(session["id"])
    assert len(changes) == 2

    result = revert.revert_change(guard, session["id"], changes[-1]["id"])
    assert result["ok"]
    assert (workspace / "src" / "app.py").read_text(encoding="utf-8") == "print('one')\n"

    # Reverting again is a no-op.
    again = revert.revert_change(guard, session["id"], changes[-1]["id"])
    assert again.get("already_reverted")


async def test_revert_deleted_file_restores_it(tool_ctx: ToolContext, session: dict, guard: PathGuard, workspace: Path) -> None:
    await files_tool.delete_file(tool_ctx, path="README.md")
    assert not (workspace / "README.md").exists()
    revert.revert_session(guard, session["id"])
    assert (workspace / "README.md").read_text(encoding="utf-8") == "# Demo\n"


async def test_revert_whole_session_removes_created_files(
    tool_ctx: ToolContext, session: dict, guard: PathGuard, workspace: Path
) -> None:
    await files_tool.write_file(tool_ctx, path="created.py", content="x = 1\n")
    await files_tool.edit_file(tool_ctx, path="src/app.py", old_text="hello", new_text="goodbye")
    result = revert.revert_session(guard, session["id"])
    assert result["count"] == 2
    assert not (workspace / "created.py").exists()
    assert (workspace / "src" / "app.py").read_text(encoding="utf-8") == "print('hello')\n"

    # Everything is marked reverted so a second call does nothing.
    assert revert.revert_session(guard, session["id"])["count"] == 0


async def test_revert_unknown_change_raises(guard: PathGuard, session: dict) -> None:
    import pytest

    with pytest.raises(KeyError):
        revert.revert_change(guard, session["id"], 999999)


async def test_checkpoint_events_are_emitted(tool_ctx: ToolContext, emitter) -> None:
    await files_tool.write_file(tool_ctx, path="evt.txt", content="hi")
    from backend.models import EventType

    assert EventType.CHECKPOINT in emitter.types()
    assert EventType.FILE_CHANGED in emitter.types()
    checkpoint_event = emitter.find(EventType.CHECKPOINT)[0]
    assert checkpoint_event["path"] == "evt.txt"
    assert checkpoint_event["change_id"] > 0


async def test_manual_change_records_added_removed(tool_ctx: ToolContext, session: dict) -> None:
    await files_tool.edit_file(tool_ctx, path="src/app.py", old_text="print('hello')", new_text="print('a')\nprint('b')")
    change = db.list_changes(session["id"])[-1]
    assert change["added"] == 2
    assert change["removed"] == 1
