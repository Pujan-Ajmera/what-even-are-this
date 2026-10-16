"""Shared pytest fixtures for the Orbit test-suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import db  # noqa: E402
from backend.safety.path_guard import PathGuard  # noqa: E402
from backend.tools.registry import ToolContext  # noqa: E402


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "src").mkdir()
    (ws / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (ws / "README.md").write_text("# Demo\n", encoding="utf-8")
    return ws


@pytest.fixture()
def guard(workspace: Path) -> PathGuard:
    return PathGuard(workspace)


@pytest.fixture()
def database(tmp_path: Path):
    db.reset_for_tests(tmp_path / "orbit-test.db")
    return db


@pytest.fixture()
def session(database, workspace: Path) -> dict:
    return database.create_session(
        title="test",
        workspace=str(workspace),
        model="fake:1b",
        mode="normal",
        approval_mode="full_auto",
    )


class RecordingEmitter:
    def __init__(self) -> None:
        self.events: list[tuple[str, str | None, dict]] = []

    def __call__(self, event_type: str, session_id: str | None = None, **data) -> None:
        self.events.append((event_type, session_id, data))

    def types(self) -> list[str]:
        return [e[0] for e in self.events]

    def find(self, event_type: str) -> list[dict]:
        return [e[2] for e in self.events if e[0] == event_type]


@pytest.fixture()
def emitter() -> RecordingEmitter:
    return RecordingEmitter()


@pytest.fixture()
def tool_ctx(session, guard: PathGuard, emitter: RecordingEmitter) -> ToolContext:
    return ToolContext(
        session_id=session["id"],
        guard=guard,
        emit=emitter,
        approval_mode="full_auto",
        mode="normal",
        workspace=str(guard.root),
    )
