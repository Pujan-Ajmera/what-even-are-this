"""Revert support: undo one agent change, or everything a session did.

Snapshots taken by :mod:`services.checkpoints` hold the *original* content, so a
revert is just "write it back" (or delete the file when it did not exist before).
"""

from __future__ import annotations

from typing import Any

from .. import db
from ..models import EventType
from ..safety.path_guard import PathGuard
from . import checkpoints
from .events import bus


def revert_change(guard: PathGuard, session_id: str, change_id: int) -> dict[str, Any]:
    change = db.get_change(change_id)
    if not change or change["session_id"] != session_id:
        raise KeyError(f"Change {change_id} not found in session {session_id}")
    if change["reverted"]:
        return {"ok": True, "already_reverted": True, "path": change["path"]}
    checkpoints.restore(guard, change["path"], change["before"])
    db.mark_change_reverted(change_id)
    bus.emit(
        EventType.FILE_CHANGED,
        session_id,
        path=change["path"],
        content=change["before"],
        deleted=change["before"] is None,
        reverted=True,
    )
    return {"ok": True, "path": change["path"], "reverted": True}


def revert_session(guard: PathGuard, session_id: str) -> dict[str, Any]:
    """Undo every non-reverted change, newest first."""
    changes = [c for c in db.list_changes(session_id) if not c["reverted"]]
    reverted: list[str] = []
    for change in reversed(changes):
        try:
            checkpoints.restore(guard, change["path"], change["before"])
        except Exception:  # noqa: BLE001 - keep going, report at the end
            continue
        db.mark_change_reverted(change["id"])
        reverted.append(change["path"])
        bus.emit(
            EventType.FILE_CHANGED,
            session_id,
            path=change["path"],
            content=change["before"],
            deleted=change["before"] is None,
            reverted=True,
        )
    bus.emit(EventType.INFO, session_id, message=f"Reverted {len(reverted)} change(s).")
    return {"ok": True, "reverted": reverted, "count": len(reverted)}
