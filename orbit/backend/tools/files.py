"""File-system tools: list_dir, read_file, write_file, edit_file, delete_file,
search_files, find_files.

All paths are resolved through the workspace :class:`PathGuard`, so traversal and
symlink escapes are impossible.
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Any, Iterator

from ..config import get_config
from ..services import checkpoints
from ..services.workspace import is_ignored, is_probably_text, list_tree, read_text, write_text
from ..safety.approvals import ACTION_DELETE, ACTION_EDIT, ACTION_WRITE
from .registry import ToolContext, ToolSpec, commit_change, guarded, registry

MAX_READ_CHARS = 60_000
MAX_SEARCH_RESULTS = 200
MAX_SCANNED_FILE_BYTES = 1_500_000


def _truncate_note(total: int, shown: int, unit: str = "lines") -> str:
    return f"[truncated: showing {shown} of {total} {unit}]"


# ---------------------------------------------------------------------------
# list_dir
# ---------------------------------------------------------------------------
@guarded
async def list_dir(ctx: ToolContext, path: str = ".", depth: int = 1) -> dict[str, Any]:
    entries = list_tree(ctx.guard, path, depth=depth)
    lines = [f"{e['type'][0].upper()} {e['path']}" + (f" ({e['size']}b)" if e["type"] == "file" else "") for e in entries]
    listing = f"{path}/ ({len(entries)} entries)\n" + "\n".join(lines) if entries else f"{path}/ is empty"
    return {"ok": True, "path": path, "count": len(entries), "entries": entries, "listing": listing}


# ---------------------------------------------------------------------------
# read_file
# ---------------------------------------------------------------------------
@guarded
async def read_file(
    ctx: ToolContext,
    path: str,
    start_line: int | None = None,
    end_line: int | None = None,
) -> dict[str, Any]:
    rel = ctx.guard.rel(path)
    target = ctx.guard.resolve(path, must_exist=True)
    if target.is_dir():
        return {"ok": False, "error": f"'{rel}' is a directory, use list_dir instead."}
    content = read_text(ctx.guard, rel)
    lines = content.splitlines()
    total = len(lines)

    s = max(1, int(start_line)) if start_line else 1
    e = int(end_line) if end_line else total
    s = min(s, total) if total else 1
    e = max(s, min(e, total)) if total else 0
    window = lines[s - 1 : e]
    text = "\n".join(window)

    truncated = False
    note = ""
    if len(text) > MAX_READ_CHARS:
        head = text[: MAX_READ_CHARS // 2]
        tail = text[-MAX_READ_CHARS // 2 :]
        text = f"{head}\n\n... [truncated {len(text) - MAX_READ_CHARS} characters in the middle] ...\n\n{tail}"
        truncated = True
        note = _truncate_note(len(content), MAX_READ_CHARS, "characters")
    numbering = "\n".join(f"{s + i:>5} | {line}" for i, line in enumerate(window))
    if truncated:
        numbering = note + "\n" + numbering

    return {
        "ok": True,
        "path": rel,
        "total_lines": total,
        "start_line": s,
        "end_line": e,
        "truncated": truncated or (s > 1 or e < total),
        "content": text,
        "numbered": numbering,
        "message": (
            f"Read {rel} lines {s}-{e} of {total}."
            + (f" {_truncate_note(total, len(window))}" if s > 1 or e < total else "")
        ),
    }


# ---------------------------------------------------------------------------
# write_file
# ---------------------------------------------------------------------------
@guarded
async def write_file(ctx: ToolContext, path: str, content: str) -> dict[str, Any]:
    rel = ctx.guard.rel(path)
    existed = ctx.guard.is_file(rel)
    before = read_text(ctx.guard, rel) if existed else None

    def apply() -> None:
        target = ctx.guard.resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="")

    return await commit_change(
        ctx,
        ACTION_WRITE,
        rel,
        before=before,
        after=content,
        apply_fn=apply,
        description=("Overwrote" if existed else "Created"),
    )


# ---------------------------------------------------------------------------
# edit_file  (exact-match search/replace - the reliable way to change a file)
# ---------------------------------------------------------------------------
@guarded
async def edit_file(
    ctx: ToolContext,
    path: str,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
) -> dict[str, Any]:
    rel = ctx.guard.rel(path)
    if not ctx.guard.is_file(rel):
        return {
            "ok": False,
            "error": f"'{rel}' does not exist. Use write_file to create a new file.",
        }
    before = read_text(ctx.guard, rel)
    occurrences = before.count(old_text)
    if occurrences == 0:
        hint = ""
        stripped = old_text.strip()
        if stripped and stripped in before:
            hint = " The text matches when ignoring surrounding whitespace - include the exact indentation."
        return {
            "ok": False,
            "error": f"old_text was not found in {rel}. Make old_text match the file exactly (including indentation).{hint}",
        }
    if occurrences > 1 and not replace_all:
        return {
            "ok": False,
            "error": (
                f"old_text appears {occurrences} times in {rel}; it must be unique. "
                "Include more surrounding context, or pass replace_all=true."
            ),
        }
    after = before.replace(old_text, new_text, -1 if replace_all else 1)
    if after == before:
        return {"ok": False, "error": "old_text and new_text are identical; nothing to do."}

    def apply() -> None:
        write_text(ctx.guard, rel, after)

    result = await commit_change(
        ctx,
        ACTION_EDIT,
        rel,
        before=before,
        after=after,
        apply_fn=apply,
        description=f"Edited {occurrences} occurrence(s) in",
    )
    if result.get("ok"):
        result["occurrences"] = occurrences
    return result


# ---------------------------------------------------------------------------
# delete_file
# ---------------------------------------------------------------------------
@guarded
async def delete_file(ctx: ToolContext, path: str) -> dict[str, Any]:
    rel = ctx.guard.rel(path)
    target = ctx.guard.resolve(path)
    if not target.exists():
        return {"ok": False, "error": f"'{rel}' does not exist."}
    if target.is_dir():
        return {"ok": False, "error": f"'{rel}' is a directory. delete_file only removes files."}

    before = read_text(ctx.guard, rel)

    def apply() -> None:
        target.unlink()

    return await commit_change(
        ctx,
        ACTION_DELETE,
        rel,
        before=before,
        after=None,
        apply_fn=apply,
        description="Deleted",
    )


# ---------------------------------------------------------------------------
# search_files
# ---------------------------------------------------------------------------
def _iter_workspace_files(guard: Any, base_rel: str, max_files: int = 20_000) -> Iterator[Path]:
    base = guard.resolve(base_rel)
    count = 0
    if base.is_file():
        yield base
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not is_ignored(d)]
        for name in filenames:
            if is_ignored(name):
                continue
            path = Path(dirpath) / name
            count += 1
            if count > max_files:
                return
            yield path


@guarded
async def search_files(
    ctx: ToolContext,
    pattern: str,
    path: str = ".",
    include: str = "",
    max_results: int = 60,
) -> dict[str, Any]:
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return {"ok": False, "error": f"Invalid regex: {exc}"}
    max_results = max(1, min(int(max_results), MAX_SEARCH_RESULTS))
    matches: list[dict[str, Any]] = []
    scanned = 0
    for file_path in _iter_workspace_files(ctx.guard, path):
        try:
            rel = ctx.guard.rel(file_path)
        except Exception:
            continue
        if include and not fnmatch.fnmatch(rel, include) and not fnmatch.fnmatch(file_path.name, include):
            continue
        if not is_probably_text(file_path):
            continue
        try:
            if file_path.stat().st_size > MAX_SCANNED_FILE_BYTES:
                continue
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except (OSError, UnicodeDecodeError):
            continue
        scanned += 1
        for idx, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                matches.append({"file": rel, "line": idx, "text": line.strip()[:300]})
                if len(matches) >= max_results:
                    break
        if len(matches) >= max_results:
            break
    formatted = "\n".join(f"{m['file']}:{m['line']}: {m['text']}" for m in matches)
    return {
        "ok": True,
        "pattern": pattern,
        "count": len(matches),
        "scanned_files": scanned,
        "results": matches,
        "matches": formatted or "(no matches)",
        "message": f"{len(matches)} match(es) for /{pattern}/ across {scanned} files",
    }


# ---------------------------------------------------------------------------
# find_files
# ---------------------------------------------------------------------------
@guarded
async def find_files(ctx: ToolContext, glob: str, path: str = ".", max_results: int = 100) -> dict[str, Any]:
    base = ctx.guard.resolve(path)
    if not base.exists():
        return {"ok": False, "error": f"'{path}' does not exist."}
    pattern = glob.replace("\\", "/")
    found: list[str] = []
    for file_path in _iter_workspace_files(ctx.guard, path):
        rel = ctx.guard.rel(file_path)
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(file_path.name, pattern) or fnmatch.fnmatch(rel, f"**/{pattern}"):
            found.append(rel)
        if len(found) >= max_results:
            break
    return {
        "ok": True,
        "glob": glob,
        "count": len(found),
        "files": found,
        "matches": "\n".join(found) or "(no files)",
    }


# ---------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------
def register() -> None:
    registry.register(
        ToolSpec(
            name="list_dir",
            description="List the entries of a directory inside the workspace.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory, relative to the workspace. Use '.' for the root."},
                    "depth": {"type": "integer", "description": "Reserved; listings are one level deep."},
                },
                "required": [],
            },
            handler=list_dir,
        )
    )
    registry.register(
        ToolSpec(
            name="read_file",
            description="Read a text file, optionally a line range. Large files are truncated.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to the workspace."},
                    "start_line": {"type": "integer", "description": "1-based first line (optional)."},
                    "end_line": {"type": "integer", "description": "Inclusive last line (optional)."},
                },
                "required": ["path"],
            },
            handler=read_file,
        )
    )
    registry.register(
        ToolSpec(
            name="write_file",
            description=(
                "Create a file or completely overwrite it. Prefer edit_file for existing files - "
                "overwriting risks losing content you have not read."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to the workspace."},
                    "content": {"type": "string", "description": "Full new file content."},
                },
                "required": ["path", "content"],
            },
            handler=write_file,
            mutating=True,
            action=ACTION_WRITE,
        )
    )
    registry.register(
        ToolSpec(
            name="edit_file",
            description=(
                "Exact-match search/replace in an existing file. old_text must appear exactly once "
                "(otherwise include more context or set replace_all=true). This is the preferred way "
                "to change existing code."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to the workspace."},
                    "old_text": {"type": "string", "description": "Exact text to find, including indentation."},
                    "new_text": {"type": "string", "description": "Replacement text."},
                    "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)."},
                },
                "required": ["path", "old_text", "new_text"],
            },
            handler=edit_file,
            mutating=True,
            action=ACTION_EDIT,
        )
    )
    registry.register(
        ToolSpec(
            name="delete_file",
            description="Delete a single file from the workspace.",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string", "description": "File path relative to the workspace."}},
                "required": ["path"],
            },
            handler=delete_file,
            mutating=True,
            action=ACTION_DELETE,
        )
    )
    registry.register(
        ToolSpec(
            name="search_files",
            description="Regex-search file contents in the workspace. Returns file:line:snippet.",
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Python regular expression."},
                    "path": {"type": "string", "description": "Directory to search (default '.')."},
                    "include": {"type": "string", "description": "Optional glob to filter files, e.g. '*.py'."},
                    "max_results": {"type": "integer", "description": "Max matches (default 60)."},
                },
                "required": ["pattern"],
            },
            handler=search_files,
        )
    )
    registry.register(
        ToolSpec(
            name="find_files",
            description="Find files by glob pattern, e.g. '*.ts' or 'src/**/*.css'.",
            parameters={
                "type": "object",
                "properties": {
                    "glob": {"type": "string", "description": "Glob pattern."},
                    "path": {"type": "string", "description": "Directory to search (default '.')."},
                    "max_results": {"type": "integer", "description": "Max files (default 100)."},
                },
                "required": ["glob"],
            },
            handler=find_files,
        )
    )


register()
