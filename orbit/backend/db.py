"""SQLite persistence for Orbit (stdlib ``sqlite3`` only - no ORM needed).

Tables
------
sessions : one row per agent session (title, workspace, model, modes, status)
messages : the conversation log, also used to rebuild agent context
changes  : every file mutation the agent made, with before/after snapshots
kv       : small key/value store for global UI settings

The database file lives at ``<orbit>/orbit.db`` by default (gitignored).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import get_config

_LOCK = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    title         TEXT NOT NULL DEFAULT 'New session',
    workspace     TEXT NOT NULL DEFAULT '',
    model         TEXT NOT NULL DEFAULT '',
    mode          TEXT NOT NULL DEFAULT 'normal',
    approval_mode TEXT NOT NULL DEFAULT 'auto_edits',
    status        TEXT NOT NULL DEFAULT 'idle',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    meta          TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    seq        INTEGER NOT NULL,
    role       TEXT NOT NULL,
    content    TEXT NOT NULL DEFAULT '',
    thinking   TEXT NOT NULL DEFAULT '',
    tool_calls TEXT NOT NULL DEFAULT '[]',
    tool_name  TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, seq);

CREATE TABLE IF NOT EXISTS changes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     TEXT NOT NULL,
    step           INTEGER NOT NULL DEFAULT 0,
    path           TEXT NOT NULL,
    kind           TEXT NOT NULL,
    before         TEXT,
    after          TEXT,
    added          INTEGER NOT NULL DEFAULT 0,
    removed        INTEGER NOT NULL DEFAULT 0,
    reverted       INTEGER NOT NULL DEFAULT 0,
    snapshot_path  TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_changes_session ON changes(session_id, id);

CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        path = Path(get_config().settings.database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(path), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


def init_db() -> None:
    with _LOCK:
        conn = _connect()
        conn.executescript(SCHEMA)
        conn.commit()


def reset_for_tests(path: str | Path) -> None:
    """Point the store at a fresh database file (used by the test-suite)."""
    global _conn
    with _LOCK:
        if _conn is not None:
            _conn.close()
        _conn = None
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(p), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript(SCHEMA)
        _conn.commit()


def _rows(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with _LOCK:
        cur = _connect().execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]


def _row(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _exec(sql: str, params: Iterable[Any] = ()) -> int:
    with _LOCK:
        conn = _connect()
        cur = conn.execute(sql, tuple(params))
        conn.commit()
        return cur.lastrowid or 0


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------
def create_session(
    title: str = "New session",
    workspace: str = "",
    model: str = "",
    mode: str = "normal",
    approval_mode: str = "auto_edits",
    meta: dict[str, Any] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    sid = session_id or f"ses_{uuid.uuid4().hex[:16]}"
    ts = now_iso()
    _exec(
        """INSERT INTO sessions (id, title, workspace, model, mode, approval_mode, status, created_at, updated_at, meta)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (sid, title, workspace, model, mode, approval_mode, "idle", ts, ts, json.dumps(meta or {})),
    )
    return get_session(sid)  # type: ignore[return-value]


def get_session(session_id: str) -> dict[str, Any] | None:
    row = _row("SELECT * FROM sessions WHERE id=?", (session_id,))
    if row:
        row["meta"] = json.loads(row.get("meta") or "{}")
    return row


def list_sessions() -> list[dict[str, Any]]:
    rows = _rows("SELECT * FROM sessions ORDER BY updated_at DESC")
    for r in rows:
        r["meta"] = json.loads(r.get("meta") or "{}")
    return rows


def update_session(session_id: str, **fields: Any) -> dict[str, Any] | None:
    if not fields:
        return get_session(session_id)
    if "meta" in fields and not isinstance(fields["meta"], str):
        fields["meta"] = json.dumps(fields["meta"])
    fields["updated_at"] = now_iso()
    cols = ", ".join(f"{k}=?" for k in fields)
    _exec(f"UPDATE sessions SET {cols} WHERE id=?", (*fields.values(), session_id))
    return get_session(session_id)


def touch_session(session_id: str) -> None:
    _exec("UPDATE sessions SET updated_at=? WHERE id=?", (now_iso(), session_id))


def delete_session(session_id: str) -> None:
    _exec("DELETE FROM messages WHERE session_id=?", (session_id,))
    _exec("DELETE FROM changes WHERE session_id=?", (session_id,))
    _exec("DELETE FROM sessions WHERE id=?", (session_id,))


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------
def add_message(
    session_id: str,
    role: str,
    content: str = "",
    thinking: str = "",
    tool_calls: list[dict[str, Any]] | None = None,
    tool_name: str = "",
) -> int:
    row = _row("SELECT COALESCE(MAX(seq), 0) AS m FROM messages WHERE session_id=?", (session_id,))
    seq = int(row["m"]) + 1 if row else 1
    mid = _exec(
        """INSERT INTO messages (session_id, seq, role, content, thinking, tool_calls, tool_name, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            session_id,
            seq,
            role,
            content,
            thinking,
            json.dumps(tool_calls or []),
            tool_name,
            now_iso(),
        ),
    )
    touch_session(session_id)
    return mid


def get_messages(session_id: str, limit: int | None = None) -> list[dict[str, Any]]:
    if limit:
        rows = _rows(
            "SELECT * FROM (SELECT * FROM messages WHERE session_id=? ORDER BY seq DESC LIMIT ?) ORDER BY seq ASC",
            (session_id, limit),
        )
    else:
        rows = _rows("SELECT * FROM messages WHERE session_id=? ORDER BY seq ASC", (session_id,))
    for r in rows:
        r["tool_calls"] = json.loads(r.get("tool_calls") or "[]")
    return rows


def delete_messages_from(session_id: str, seq: int) -> None:
    _exec("DELETE FROM messages WHERE session_id=? AND seq>=?", (session_id, seq))


def clear_messages(session_id: str) -> None:
    _exec("DELETE FROM messages WHERE session_id=?", (session_id,))


# --------------------------------------------------------------------------
# Changes / checkpoints
# --------------------------------------------------------------------------
def add_change(
    session_id: str,
    step: int,
    path: str,
    kind: str,
    before: str | None,
    after: str | None,
    added: int,
    removed: int,
    snapshot_path: str = "",
) -> int:
    return _exec(
        """INSERT INTO changes (session_id, step, path, kind, before, after, added, removed, snapshot_path, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (session_id, step, path, kind, before, after, added, removed, snapshot_path, now_iso()),
    )


def list_changes(session_id: str) -> list[dict[str, Any]]:
    return _rows("SELECT * FROM changes WHERE session_id=? ORDER BY id ASC", (session_id,))


def get_change(change_id: int) -> dict[str, Any] | None:
    return _row("SELECT * FROM changes WHERE id=?", (change_id,))


def mark_change_reverted(change_id: int) -> None:
    _exec("UPDATE changes SET reverted=1 WHERE id=?", (change_id,))


def delete_change(change_id: int) -> None:
    _exec("DELETE FROM changes WHERE id=?", (change_id,))


# --------------------------------------------------------------------------
# Key/value settings
# --------------------------------------------------------------------------
def kv_get(key: str, default: Any = None) -> Any:
    row = _row("SELECT value FROM kv WHERE key=?", (key,))
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return default


def kv_set(key: str, value: Any) -> None:
    _exec(
        "INSERT INTO kv (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
