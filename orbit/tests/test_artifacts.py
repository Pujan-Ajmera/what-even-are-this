"""Artifacts: task list rendering/parsing, marking, plan and walkthrough files."""

from __future__ import annotations

import pytest

from backend.services import artifacts as art

GOAL = "add a health endpoint"


def test_render_and_parse_roundtrip(guard, session) -> None:
    tasks = [
        {"id": 1, "title": "Explore the app", "status": "done"},
        {"id": 2, "title": "Add the route", "status": "in_progress"},
        {"id": 3, "title": "Run the tests", "status": "todo"},
    ]
    content = art.update_task_list(guard, session["id"], tasks, GOAL)
    assert "- [x] 1. Explore the app" in content
    assert "- [~] 2. Add the route" in content
    assert "- [ ] 3. Run the tests" in content
    assert "Progress: 1/3" in content
    assert GOAL in content

    parsed = art.parse_task_list(content)
    assert [t["title"] for t in parsed] == ["Explore the app", "Add the route", "Run the tests"]
    assert parsed[1]["status"] == "in_progress"


def test_mark_task_updates_and_keeps_goal(guard, session) -> None:
    art.update_task_list(guard, session["id"], [{"id": 1, "title": "one", "status": "todo"}], GOAL)
    content, tasks = art.mark_task(guard, session["id"], 1, "done")
    assert tasks[0]["status"] == "done"
    assert GOAL in content


def test_mark_task_accepts_synonyms(guard, session) -> None:
    art.update_task_list(guard, session["id"], [{"id": 1, "title": "one"}, {"id": 2, "title": "two"}], GOAL)
    _, tasks = art.mark_task(guard, session["id"], "2", "completed")
    assert tasks[1]["status"] == "done"
    _, tasks = art.mark_task(guard, session["id"], 1, "doing")
    assert tasks[0]["status"] == "in_progress"


def test_mark_task_unknown_id_raises(guard, session) -> None:
    art.update_task_list(guard, session["id"], [{"id": 1, "title": "one"}], GOAL)
    with pytest.raises(ValueError):
        art.mark_task(guard, session["id"], 99, "done")


def test_parse_handles_loose_markdown() -> None:
    md = """
# Tasks
- [ ] 1. First thing
* [x] Second thing
- [~] 3) Third thing
not a task
"""
    tasks = art.parse_task_list(md)
    assert len(tasks) == 3
    assert tasks[1]["status"] == "done"
    assert tasks[0]["status"] == "todo"


def test_parse_empty_returns_nothing() -> None:
    assert art.parse_task_list("") == []
    assert art.parse_task_list("# nothing here") == []


def test_scaffold_creates_three_artifacts(guard, session) -> None:
    art.ensure_scaffold(guard, session["id"], GOAL)
    names = {a["name"] for a in art.list_artifacts(guard, session["id"])}
    assert names == {"task_list.md", "implementation_plan.md", "walkthrough.md"}
    assert GOAL in art.read_artifact(guard, session["id"], art.PLAN)
    assert "Task list" in art.read_artifact(guard, session["id"], art.TASK_LIST)


def test_scaffold_does_not_overwrite(guard, session) -> None:
    art.ensure_scaffold(guard, session["id"], GOAL)
    art.write_artifact(guard, session["id"], art.PLAN, "# My custom plan\n")
    art.ensure_scaffold(guard, session["id"], GOAL)
    assert art.read_artifact(guard, session["id"], art.PLAN) == "# My custom plan\n"


def test_artifact_name_is_sanitised(guard, session) -> None:
    name = art.write_artifact(guard, session["id"], "../../evil", "x")
    assert "/" not in name and "\\" not in name
    assert ".." not in name
    assert name.endswith(".md")
    # The file really is inside the artifacts directory.
    root = art.artifacts_root(guard, session["id"])
    assert (root / name).is_file()
    assert (root / name).resolve().parent == root.resolve()


def test_missing_artifact_returns_empty(guard, session) -> None:
    assert art.read_artifact(guard, session["id"], "nope") == ""


def test_append_walkthrough(guard, session) -> None:
    art.ensure_scaffold(guard, session["id"], GOAL)
    art.append_walkthrough(guard, session["id"], "## Extra\nmore detail")
    content = art.read_artifact(guard, session["id"], art.WALKTHROUGH)
    assert "Extra" in content and "more detail" in content
