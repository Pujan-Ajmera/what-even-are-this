"""Subprocess runner, workspace helpers and the per-file lock."""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

import pytest

from backend.services.runner import run_command
from backend.services.workspace import (
    FileLockRegistry,
    is_ignored,
    is_probably_text,
    list_tree,
    read_lines,
    write_text,
)


async def test_run_command_captures_stdout_and_exit_code(tmp_path: Path) -> None:
    result = await run_command("echo hello", tmp_path)
    assert result.ok
    assert "hello" in result.stdout
    assert result.exit_code == 0
    assert result.duration > 0


async def test_run_command_nonzero_exit_code(tmp_path: Path) -> None:
    result = await run_command(f'"{sys.executable}" -c "import sys; sys.exit(3)"', tmp_path)
    assert result.exit_code == 3
    assert not result.ok


async def test_run_command_streams_output_live(tmp_path: Path) -> None:
    seen: list[tuple[str, str]] = []

    async def on_output(text: str, stream: str) -> None:
        seen.append((text, stream))

    command = f'"{sys.executable}" -c "print(\'one\'); print(\'two\')"'
    await run_command(command, tmp_path, on_output=on_output)
    joined = "".join(t for t, _ in seen)
    assert "one" in joined and "two" in joined


async def test_run_command_stderr_is_separate(tmp_path: Path) -> None:
    command = f'"{sys.executable}" -c "import sys; sys.stderr.write(\'boom\\n\')"'
    result = await run_command(command, tmp_path)
    assert "boom" in result.stderr


async def test_run_command_times_out(tmp_path: Path) -> None:
    started = time.perf_counter()
    result = await run_command(f'"{sys.executable}" -c "import time; time.sleep(30)"', tmp_path, timeout=1.5)
    elapsed = time.perf_counter() - started
    assert result.timed_out
    assert not result.ok
    assert elapsed < 15
    assert result.notes


async def test_run_command_can_be_cancelled(tmp_path: Path) -> None:
    cancel = asyncio.Event()

    async def cancel_soon() -> None:
        await asyncio.sleep(0.4)
        cancel.set()

    asyncio.create_task(cancel_soon())
    result = await run_command(
        f'"{sys.executable}" -c "import time; time.sleep(30)"',
        tmp_path,
        timeout=30,
        cancel_event=cancel,
    )
    assert result.cancelled


async def test_run_command_writes_into_the_workspace(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    await run_command(f'echo data > "{target}"', tmp_path)
    assert target.read_text(encoding="utf-8").strip() == "data"


async def test_run_command_bad_command_is_reported(tmp_path: Path) -> None:
    result = await run_command("definitely-not-a-real-binary-xyz --version", tmp_path)
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# workspace helpers
# ---------------------------------------------------------------------------
def test_is_ignored_matches_names_and_globs() -> None:
    assert is_ignored("node_modules")
    assert is_ignored("__pycache__")
    assert is_ignored(".git")
    assert not is_ignored("src")
    assert not is_ignored("app.py")


def test_is_probably_text() -> None:
    assert is_probably_text(Path("a.py"))
    assert is_probably_text(Path("README.md"))
    assert is_probably_text(Path("Dockerfile"))
    assert not is_probably_text(Path("image.png"))


def test_list_tree_is_sorted_with_dirs_first(guard) -> None:
    entries = list_tree(guard, ".")
    types = [e["type"] for e in entries]
    assert types[0] == "dir"
    assert any(e["name"] == "src" for e in entries)


def test_list_tree_on_missing_directory_raises(guard) -> None:
    with pytest.raises(FileNotFoundError):
        list_tree(guard, "nope")


def test_read_lines_range(guard) -> None:
    write_text(guard, "n.txt", "\n".join(str(i) for i in range(1, 21)))
    text, total, truncated = read_lines(guard, "n.txt", 5, 7)
    assert text == "5\n6\n7"
    assert total == 20
    assert truncated


def test_write_text_refuses_directories(guard) -> None:
    with pytest.raises(IsADirectoryError):
        write_text(guard, "src", "nope")


async def test_file_lock_serialises_access(tmp_path: Path) -> None:
    registry = FileLockRegistry()
    target = tmp_path / "file.txt"
    order: list[str] = []

    async def worker(tag: str, delay: float) -> None:
        async with registry.acquire(target):
            order.append(f"{tag}-enter")
            await asyncio.sleep(delay)
            order.append(f"{tag}-exit")

    await asyncio.gather(worker("a", 0.1), worker("b", 0.01))
    # Never interleaved: each enter is immediately followed by its own exit.
    assert order[0].split("-")[0] == order[1].split("-")[0]
    assert order[2].split("-")[0] == order[3].split("-")[0]
    assert registry.locked_paths() == []


async def test_file_lock_allows_different_files_concurrently(tmp_path: Path) -> None:
    registry = FileLockRegistry()
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    order: list[str] = []

    async def worker(path: Path, tag: str) -> None:
        async with registry.acquire(path):
            order.append(f"{tag}-enter")
            await asyncio.sleep(0.1)
            order.append(f"{tag}-exit")

    await asyncio.gather(worker(a, "a"), worker(b, "b"))
    # Both entered before either exited.
    assert order[0].endswith("enter") and order[1].endswith("enter")
