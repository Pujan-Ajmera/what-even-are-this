"""WebSocket fan-out for agent events.

Every connected client gets every event, each tagged with a ``session_id``. The
frontend filters: the chat view shows the active session, the Manager view shows
all of them. For a single-user local app this is simpler and more robust than
per-session subscriptions, and it makes the Manager view trivially live.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState

# Re-exported for convenience: the canonical definition lives in backend.models.
from ..models import EventType  # noqa: F401

__all__ = ["EventBus", "bus", "EventType", "now_iso"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EventBus:
    def __init__(self) -> None:
        self._queues: dict[int, asyncio.Queue[dict[str, Any]]] = {}
        self._sockets: dict[int, WebSocket] = {}
        self._writers: dict[int, asyncio.Task[None]] = {}
        self._counter = 0
        self._lock = asyncio.Lock()
        # Ring buffer of the most recent events, replayed to new clients so a
        # page reload does not lose the tail of a running session.
        self._history: list[dict[str, Any]] = []
        self._history_limit = 300
        # Local observers (no sockets involved) - used by the session manager.
        self.observers: list[Any] = []

    async def connect(self, ws: WebSocket, replay: bool = True) -> int:
        async with self._lock:
            self._counter += 1
            cid = self._counter
            self._sockets[cid] = ws
            queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=4000)
            if replay:
                for event in self._history:
                    with contextlib.suppress(asyncio.QueueFull):
                        queue.put_nowait(event)
            self._queues[cid] = queue
            self._writers[cid] = asyncio.create_task(self._writer(cid))
        return cid

    async def disconnect(self, cid: int) -> None:
        async with self._lock:
            task = self._writers.pop(cid, None)
            self._queues.pop(cid, None)
            self._sockets.pop(cid, None)
        if task:
            task.cancel()

    async def _writer(self, cid: int) -> None:
        queue = self._queues[cid]
        ws = self._sockets.get(cid)
        try:
            while True:
                event = await queue.get()
                if ws is None or ws.client_state != WebSocketState.CONNECTED:
                    break
                try:
                    await ws.send_text(json.dumps(event))
                except Exception:
                    break
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    def emit(self, event_type: str, session_id: str | None = None, **data: Any) -> None:
        """Publish an event. Safe to call from any coroutine (non-blocking)."""
        event: dict[str, Any] = {"type": event_type, "data": data, "ts": now_iso()}
        if session_id:
            event["session_id"] = session_id
        self._history.append(event)
        if len(self._history) > self._history_limit:
            del self._history[: len(self._history) - self._history_limit]
        for queue in list(self._queues.values()):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # Drop the oldest event to make room rather than stalling the agent.
                try:
                    queue.get_nowait()
                    queue.put_nowait(event)
                except Exception:
                    pass
        for observer in list(self.observers):
            try:
                observer(event)
            except Exception:
                pass

    def recent(self, session_id: str | None = None) -> list[dict[str, Any]]:
        if session_id is None:
            return list(self._history)
        return [e for e in self._history if e.get("session_id") in (session_id, None)]


bus = EventBus()
