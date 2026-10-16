"""Planning artifacts, stored as Markdown under
``<workspace>/.orbit/artifacts/<session_id>/``.

Three canonical artifacts:
  task_list.md          - live checklist (progress panel)
  implementation_plan.md- the approach / files / risks
  walkthrough.md        - final summary + how to verify
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from ..safety.path_guard import PathGuard

TASK_LIST = "task_list.md"
PLAN = "implementation_plan.md"
WALKTHROUGH = "walkthrough.md"
CANONICAL = (TASK_LIST, PLAN, WALKTHROUGH)


def artifacts_root(guard: PathGuard, session_id: str) -> Path:
    d = guard.root / ".orbit" / "artifacts" / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def artifact_path(guard: PathGuard, session_id: str, name: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    safe = re.sub(r"\.{2,}", ".", safe).lstrip(".")  # no "..", no hidden files
    if not safe:
        safe = "artifact"
    if not safe.endswith(".md"):
        safe += ".md"
    return artifacts_root(guard, session_id) / safe


def write_artifact(guard: PathGuard, session_id: str, name: str, content: str) -> str:
    path = artifact_path(guard, session_id, name)
    path.write_text(content, encoding="utf-8", newline="")
    return path.name


def read_artifact(guard: PathGuard, session_id: str, name: str) -> str:
    path = artifact_path(guard, session_id, name)
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def list_artifacts(guard: PathGuard, session_id: str) -> list[dict[str, Any]]:
    root = artifacts_root(guard, session_id)
    out: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.md")):
        stat = path.stat()
        out.append(
            {
                "name": path.name,
                "size": stat.st_size,
                "updated_at": int(stat.st_mtime * 1000),
            }
        )
    return out


def ensure_scaffold(guard: PathGuard, session_id: str, goal: str) -> None:
    """Seed the three artifacts so the UI always has something to show."""
    root = artifacts_root(guard, session_id)
    task = root / TASK_LIST
    if not task.exists():
        task.write_text(
            f"# Task list\n\nGoal: {goal}\n\n- [ ] 1. Explore the workspace\n"
            "- [ ] 2. Make the change\n- [ ] 3. Verify it works\n",
            encoding="utf-8",
        )
    plan = root / PLAN
    if not plan.exists():
        plan.write_text(
            f"# Implementation plan\n\n## Goal\n{goal}\n\n## Approach\n_Pending._\n",
            encoding="utf-8",
        )
    walk = root / WALKTHROUGH
    if not walk.exists():
        walk.write_text(
            "# Walkthrough\n\n_Will be filled in when the task completes._\n",
            encoding="utf-8",
        )


# ---------------------------------------------------------------------------
# Task list helpers
# ---------------------------------------------------------------------------
_TASK_RE = re.compile(r"^\s*[-*]\s*\[(?P<mark>[ xX~\-])\]\s*(?P<id>\d+)?[.)]?\s*(?P<title>.+?)\s*$")
STATUS_MARK = {"todo": " ", "done": "x", "in_progress": "~", "blocked": "!"}
MARK_STATUS = {" ": "todo", "x": "done", "X": "done", "~": "in_progress", "!": "blocked", "-": "todo"}


def render_task_list(tasks: list[dict[str, Any]], goal: str = "") -> str:
    lines = ["# Task list", ""]
    if goal:
        lines += [f"Goal: {goal}", ""]
    for idx, task in enumerate(tasks, start=1):
        tid = task.get("id", idx)
        title = str(task.get("title") or task.get("task") or "").strip()
        status = str(task.get("status") or "todo").lower()
        mark = STATUS_MARK.get(status, " ")
        lines.append(f"- [{mark}] {tid}. {title}")
    done = sum(1 for t in tasks if str(t.get("status", "")).lower() in ("done", "completed"))
    lines += ["", f"Progress: {done}/{len(tasks)}", ""]
    return "\n".join(lines)


def parse_task_list(content: str) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    counter = 0
    for line in content.splitlines():
        match = _TASK_RE.match(line)
        if not match:
            continue
        counter += 1
        raw_id = match.group("id")
        try:
            tid: Any = int(raw_id) if raw_id else counter
        except ValueError:
            tid = counter
        mark = match.group("mark")
        tasks.append(
            {
                "id": tid,
                "title": match.group("title").strip(),
                "status": MARK_STATUS.get(mark, "todo"),
            }
        )
    return tasks


def update_task_list(guard: PathGuard, session_id: str, tasks: list[dict[str, Any]], goal: str = "") -> str:
    # Preserve the goal line from an existing file when we are not told one.
    if not goal:
        existing = read_artifact(guard, session_id, TASK_LIST)
        m = re.search(r"^Goal:\s*(.+)$", existing, re.MULTILINE)
        goal = m.group(1).strip() if m else ""
    content = render_task_list(tasks, goal)
    write_artifact(guard, session_id, TASK_LIST, content)
    return content


def mark_task(guard: PathGuard, session_id: str, task_id: Any, status: str) -> tuple[str, list[dict[str, Any]]]:
    content = read_artifact(guard, session_id, TASK_LIST)
    tasks = parse_task_list(content)
    normalised = {"done": "done", "completed": "done", "in_progress": "in_progress",
                  "in-progress": "in_progress", "doing": "in_progress", "todo": "todo",
                  "pending": "todo", "blocked": "blocked"}
    status = normalised.get(str(status).lower().strip(), "todo")
    matched = False
    for task in tasks:
        if str(task["id"]) == str(task_id):
            task["status"] = status
            matched = True
            break
    if not matched and str(task_id).isdigit():
        idx = int(task_id) - 1
        if 0 <= idx < len(tasks):
            tasks[idx]["status"] = status
            matched = True
    if not matched:
        raise ValueError(f"No task with id {task_id!r} in the task list")
    return update_task_list(guard, session_id, tasks), tasks


def append_walkthrough(guard: PathGuard, session_id: str, section: str) -> str:
    content = read_artifact(guard, session_id, WALKTHROUGH).rstrip()
    content += "\n\n" + section.strip() + "\n"
    write_artifact(guard, session_id, WALKTHROUGH, content)
    return content


def cleanup_session(guard: PathGuard, session_id: str) -> None:
    d = guard.root / ".orbit" / "artifacts" / session_id
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
