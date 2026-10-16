"""Checkpoints: snapshot files before the agent touches them, so every change
can be diffed and reverted without git.

Layout::

    <workspace>/.orbit/checkpoints/<session_id>/step_<n>/<mirrored path>
    <workspace>/.orbit/checkpoints/<session_id>/step_<n>/manifest.json

The mirrored file holds the *original* content. ``manifest.json`` records what
was snapshotted so a step can be inspected on disk.
"""

from __future__ import annotations

import difflib
import json
import shutil
from pathlib import Path

from ..safety.path_guard import PathGuard

DATA_DIR = ".orbit"


def orbit_dir(guard: PathGuard) -> Path:
    d = guard.root / DATA_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def checkpoints_root(guard: PathGuard, session_id: str) -> Path:
    d = orbit_dir(guard) / "checkpoints" / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _mirror_path(root: Path, rel_path: str) -> Path:
    """Map ``a/b/c.py`` onto ``<root>/a/b/c.py`` with safe components."""
    parts = [p for p in Path(rel_path).as_posix().split("/") if p not in ("", ".", "..")]
    if not parts:
        parts = ["__root__"]
    return root.joinpath(*parts)


def snapshot_file(guard: PathGuard, session_id: str, step: int, rel_path: str) -> str:
    """Copy the current content of ``rel_path`` into the step directory.

    Returns the snapshot path (empty string when the file does not exist yet,
    which is the "new file" case).
    """
    step_dir = checkpoints_root(guard, session_id) / f"step_{step:04d}"
    step_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = step_dir / "manifest.json"
    manifest: dict[str, object] = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    target = guard.resolve(rel_path)
    snapshot_rel = ""
    if target.is_file():
        mirror = _mirror_path(step_dir, guard.rel(target))
        mirror.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, mirror)
        snapshot_rel = str(mirror.relative_to(step_dir))

    files = manifest.get("files")
    if not isinstance(files, list):
        files = []
    entry = {"path": guard.rel(target), "snapshot": snapshot_rel, "existed": bool(snapshot_rel)}
    files = [f for f in files if not (isinstance(f, dict) and f.get("path") == entry["path"])]
    files.append(entry)
    manifest["session_id"] = session_id
    manifest["step"] = step
    manifest["files"] = files
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return snapshot_rel


def snapshot_path(guard: PathGuard, session_id: str, step: int, rel_path: str) -> Path | None:
    step_dir = checkpoints_root(guard, session_id) / f"step_{step:04d}"
    mirror = _mirror_path(step_dir, rel_path)
    return mirror if mirror.is_file() else None


def diff_stats(before: str | None, after: str | None) -> tuple[int, int]:
    """Return ``(added, removed)`` line counts."""
    before_lines = (before or "").splitlines()
    after_lines = (after or "").splitlines()
    added = removed = 0
    for line in difflib.unified_diff(before_lines, after_lines, lineterm="", n=0):
        if line.startswith("+++") or line.startswith("---") or line.startswith("@@"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


def unified_diff(before: str | None, after: str | None, path: str) -> str:
    before_lines = (before or "").splitlines(keepends=True)
    after_lines = (after or "").splitlines(keepends=True)
    return "".join(
        difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            n=3,
        )
    )


def restore(guard: PathGuard, path: str, content: str | None) -> None:
    """Restore a file to ``content`` (or delete it when content is ``None``)."""
    target = guard.resolve(path)
    if content is None:
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="")


def cleanup_session(guard: PathGuard, session_id: str) -> None:
    d = orbit_dir(guard) / "checkpoints" / session_id
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
