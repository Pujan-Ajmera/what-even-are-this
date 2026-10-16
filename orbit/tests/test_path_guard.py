"""Path confinement: traversal, absolute paths, symlink escapes, Windows quirks."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend.safety.path_guard import PathEscapeError, PathGuard, is_inside


def test_resolves_relative_paths_inside_root(guard: PathGuard, workspace: Path) -> None:
    assert guard.resolve("src/app.py") == (workspace / "src" / "app.py").resolve()
    assert guard.resolve(".") == workspace.resolve()
    assert guard.rel("src/app.py") == "src/app.py"


def test_rejects_parent_traversal(guard: PathGuard) -> None:
    for bad in ("../secret.txt", "src/../../secret.txt", "a/b/../../../etc/passwd", "./../x"):
        with pytest.raises(PathEscapeError):
            guard.resolve(bad)


def test_rejects_absolute_paths_outside_root(guard: PathGuard) -> None:
    outside = Path.home() / "definitely-not-in-the-workspace.txt"
    with pytest.raises(PathEscapeError):
        guard.resolve(str(outside))
    with pytest.raises(PathEscapeError):
        guard.resolve("/etc/passwd")


def test_rejects_sibling_prefix_confusion(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    sibling = tmp_path / "ws-evil"
    sibling.mkdir()
    (sibling / "boom.txt").write_text("nope", encoding="utf-8")
    guard = PathGuard(root)
    with pytest.raises(PathEscapeError):
        guard.resolve(str(sibling / "boom.txt"))
    with pytest.raises(PathEscapeError):
        guard.resolve("../ws-evil/boom.txt")


def test_rejects_nul_bytes_and_device_paths(guard: PathGuard) -> None:
    with pytest.raises(PathEscapeError):
        guard.resolve("bad\x00name.txt")
    with pytest.raises(PathEscapeError):
        guard.resolve("\\\\?\\C:\\Windows\\System32")


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")

    link = root / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError, AttributeError):
        pytest.skip("symlinks are not permitted on this platform/user account")

    guard = PathGuard(root)
    with pytest.raises(PathEscapeError):
        guard.resolve("escape/secret.txt")
    # Reading through the symlink is also refused.
    with pytest.raises(PathEscapeError):
        guard.resolve(str(link / "secret.txt"))


def test_empty_path_rejected(guard: PathGuard) -> None:
    with pytest.raises(PathEscapeError):
        guard.resolve("")
    with pytest.raises(PathEscapeError):
        guard.resolve("   ")


def test_is_inside_helper(tmp_path: Path) -> None:
    root = (tmp_path / "root").resolve()
    root.mkdir()
    child = root / "a" / "b.txt"
    assert is_inside(root, root)
    assert is_inside(root, child)
    assert not is_inside(root, tmp_path / "other")
    if os.name == "nt":
        # Case-insensitive on Windows.
        assert is_inside(root, Path(str(root).upper()))


def test_must_exist_flag(guard: PathGuard) -> None:
    with pytest.raises(FileNotFoundError):
        guard.resolve("nope.txt", must_exist=True)
    # Non-existent paths are fine when we are about to create them.
    assert guard.resolve("nope.txt").name == "nope.txt"


def test_guard_creates_missing_root(tmp_path: Path) -> None:
    missing = tmp_path / "brand-new"
    guard = PathGuard(missing)
    assert guard.root.exists()
