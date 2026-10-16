"""Workspace helpers: ignore-aware directory listing, text IO, and a
per-file async lock so two parallel agent sessions never write the same file at
the same time.
"""

from __future__ import annotations

import asyncio
import fnmatch
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from ..config import get_config
from ..safety.path_guard import PathGuard

DEFAULT_IGNORES = [
    "node_modules", ".venv", "venv", "__pycache__", ".git", "dist", "build",
    ".next", ".orbit", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".idea",
    ".vscode", "coverage", "target", ".cache", ".tox", ".eggs",
]

TEXT_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".json", ".jsonc",
    ".md", ".markdown", ".txt", ".rst", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".xml", ".svg", ".sql",
    ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".java", ".kt", ".go", ".rs",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".cs", ".rb", ".php", ".swift", ".lua",
    ".r", ".m", ".jl", ".env", ".gitignore", ".dockerfile", ".vue", ".svelte",
    ".graphql", ".proto", ".tf", ".gradle", ".properties",
}


def ignore_patterns() -> list[str]:
    cfg = get_config()
    extra = cfg.yaml.workspace.ignored_dirs or []
    return DEFAULT_IGNORES + [p for p in extra if p not in DEFAULT_IGNORES]


def is_ignored(name: str) -> bool:
    for pattern in ignore_patterns():
        if pattern.startswith("*"):
            if fnmatch.fnmatch(name, pattern):
                return True
        elif name == pattern:
            return True
    return False


def is_probably_text(path: Path) -> bool:
    if path.name.lower() in ("dockerfile", "makefile", "license", "readme"):
        return True
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return True
    if path.suffix == "":
        return True
    return False


def list_tree(guard: PathGuard, rel: str = ".", depth: int = 1, show_hidden: bool = False) -> list[dict]:
    """One level (or ``depth`` levels) of a lazy directory listing."""
    target = guard.resolve(rel, must_exist=True)
    if not target.is_dir():
        raise NotADirectoryError(f"Not a directory: {rel}")
    entries: list[dict] = []
    try:
        children = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except PermissionError:
        return entries
    for child in children:
        if not show_hidden and child.name.startswith(".") and is_ignored(child.name):
            continue
        if is_ignored(child.name):
            continue
        try:
            is_dir = child.is_dir()
            size = 0 if is_dir else child.stat().st_size
        except OSError:
            continue
        entry = {
            "name": child.name,
            "path": guard.rel(child),
            "type": "dir" if is_dir else "file",
            "size": size,
            "children": None,
        }
        entries.append(entry)
    return entries


def read_text(guard: PathGuard, rel: str, max_bytes: int = 2_000_000) -> str:
    target = guard.resolve(rel, must_exist=True)
    if target.is_dir():
        raise IsADirectoryError(f"{rel} is a directory")
    data = target.read_bytes()
    if len(data) > max_bytes:
        data = data[:max_bytes]
    return data.decode("utf-8", "replace")


def read_lines(guard: PathGuard, rel: str, start_line: int | None = None, end_line: int | None = None) -> tuple[str, int, bool]:
    """Return ``(text, total_lines, truncated)``."""
    content = read_text(guard, rel)
    lines = content.splitlines()
    total = len(lines)
    s = max(0, (start_line or 1) - 1)
    e = end_line if end_line else total
    e = max(s, min(e, total))
    selected = lines[s:e]
    truncated = (s > 0) or (e < total)
    return "\n".join(selected), total, truncated


def write_text(guard: PathGuard, rel: str, content: str) -> int:
    target = guard.resolve(rel)
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"{rel} is a directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="")
    return len(content.encode("utf-8"))


# ---------------------------------------------------------------------------
# Per-file locks (shared across sessions in the same workspace)
# ---------------------------------------------------------------------------
class FileLockRegistry:
    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._users: dict[str, int] = {}
        self._guard_lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire(self, path: str | os.PathLike[str]) -> AsyncIterator[None]:
        key = os.path.normcase(str(Path(path).resolve()))
        async with self._guard_lock:
            lock = self._locks.get(key)
            if lock is None:
                lock = asyncio.Lock()
                self._locks[key] = lock
            self._users[key] = self._users.get(key, 0) + 1
        try:
            async with lock:
                yield
        finally:
            async with self._guard_lock:
                self._users[key] -= 1
                if self._users[key] <= 0:
                    self._users.pop(key, None)
                    self._locks.pop(key, None)

    def locked_paths(self) -> list[str]:
        return [k for k, lock in self._locks.items() if lock.locked()]


file_locks = FileLockRegistry()
