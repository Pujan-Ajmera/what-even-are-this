"""Strict workspace path confinement.

Every filesystem operation the agent performs goes through :class:`PathGuard`.
The guard resolves symlinks *and* normalises case (on Windows) before checking
containment, so ``../`` traversal, absolute paths, symlink escapes and Windows
case tricks are all rejected.
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["PathGuard", "PathEscapeError", "is_inside"]


class PathEscapeError(ValueError):
    """Raised when a requested path resolves outside the workspace root."""


def _norm(path: Path) -> str:
    """Normalise for comparison: resolve symlinks + case-fold on Windows."""
    return os.path.normcase(str(path))


def is_inside(root: Path, candidate: Path) -> bool:
    root_s = _norm(root)
    cand_s = _norm(candidate)
    if cand_s == root_s:
        return True
    try:
        return os.path.commonpath([root_s, cand_s]) == root_s
    except ValueError:
        # Different drives on Windows -> definitively outside.
        return False


class PathGuard:
    """Confines all reads/writes to a single workspace root."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        p = Path(root).expanduser()
        # ``resolve`` follows symlinks, so a symlinked root is stored canonically.
        self.root = p.resolve()
        if not self.root.exists():
            self.root.mkdir(parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise NotADirectoryError(f"Workspace root is not a directory: {self.root}")

    # -- core ---------------------------------------------------------------
    def resolve(self, path: str | os.PathLike[str], *, must_exist: bool = False) -> Path:
        """Resolve ``path`` (relative to the workspace, or absolute) safely.

        Raises :class:`PathEscapeError` if the result leaves the workspace.
        """
        if path is None:
            raise PathEscapeError("A path is required")
        raw = str(path).strip()
        if not raw:
            raise PathEscapeError("A path is required")
        if "\x00" in raw:
            raise PathEscapeError("Path contains a NUL byte")
        # Reject Windows device names / UNC abuses early.
        if raw.startswith("\\\\?\\") or raw.startswith("\\\\.\\"):
            raise PathEscapeError("Device paths are not allowed")

        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate

        # `resolve(strict=False)` resolves every existing symlink in the chain,
        # which is what catches symlink escapes to outside the workspace.
        resolved = candidate.resolve(strict=False)

        if not is_inside(self.root, resolved):
            raise PathEscapeError(
                f"Path escapes the workspace: {raw!r} resolves to {resolved}"
            )
        if must_exist and not resolved.exists():
            raise FileNotFoundError(f"No such file or directory: {raw}")
        # A path that exists but is a symlink pointing outside is already covered
        # by `resolve()` above. Double-check the final target too.
        if resolved.exists():
            real = resolved.resolve()
            if not is_inside(self.root, real):
                raise PathEscapeError(f"Symlink escapes the workspace: {raw!r} -> {real}")
        return resolved

    def rel(self, path: str | os.PathLike[str]) -> str:
        """Workspace-relative POSIX path (used in messages, events and checkpoints)."""
        resolved = self.resolve(path)
        try:
            return resolved.relative_to(self.root).as_posix()
        except ValueError:
            return resolved.as_posix()

    def display(self, path: str | os.PathLike[str]) -> str:
        return self.rel(path)

    # -- convenience checks -------------------------------------------------
    def exists(self, path: str) -> bool:
        try:
            return self.resolve(path).exists()
        except (PathEscapeError, OSError):
            return False

    def is_file(self, path: str) -> bool:
        try:
            return self.resolve(path).is_file()
        except (PathEscapeError, OSError):
            return False

    def is_dir(self, path: str) -> bool:
        try:
            return self.resolve(path).is_dir()
        except (PathEscapeError, OSError):
            return False
