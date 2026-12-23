"""Event bus bridging SQLite persistence, Redis Pub/Sub, and live gRPC streams."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any
from orchestrator.db import Database, now_ms
from orchestrator.generated import mission_control_pb2 as pb
from orchestrator.queue import TaskQueue


def event_dict_to_proto(data: dict[str, Any]) -> pb.MissionEvent:
    return pb.MissionEvent(
        event_id=str(data.get("event_id", "")),
        task_id=str(data.get("task_id", "")),
        session_id=str(data.get("session_id", "")),
        status=int(data.get("status", pb.TASK_STATUS_UNSPECIFIED)),
        level=int(data.get("level", pb.LOG_LEVEL_INFO)),
        source=str(data.get("source", "")),
        message=str(data.get("message", "")),
        token_delta=str(data.get("token_delta", "")),
        payload_json=str(data.get("payload_json", "{}")),
        timestamp_ms=int(data.get("timestamp_ms", 0)),
    )


def approval_dict_to_proto(row: dict[str, Any]) -> pb.ApprovalItem:
    try:
        previews = json.loads(row.get("preview_media_json") or "[]")
    except Exception:
        previews = []
    return pb.ApprovalItem(
        approval_id=str(row["approval_id"]),
        task_id=str(row.get("task_id", "")),
        kind=str(row.get("kind", "")),
        platform=int(row.get("platform", pb.SOCIAL_PLATFORM_UNSPECIFIED)),
        summary=str(row.get("summary", "")),
        payload_json=str(row.get("payload_json", "{}")),
        preview_media_paths=[str(p) for p in previews],
        status=int(row.get("status", pb.APPROVAL_STATUS_UNSPECIFIED)),
        created_at_ms=int(row.get("created_at_ms", 0)),
        resolved_at_ms=int(row.get("resolved_at_ms", 0)),
    )


class EventBus:
    """Publishes MissionEvents to SQLite, Redis/memory PubSub, and local listeners."""

    def __init__(self, db: Database, queue: TaskQueue) -> None:
        self._db = db
        self._queue = queue
        self._local_listeners: set[asyncio.Queue[dict[str, Any]]] = set()

    async def emit(
        self,
        *,
        task_id: str = "",
        session_id: str = "",
        status: int = pb.TASK_STATUS_UNSPECIFIED,
        level: int = pb.LOG_LEVEL_INFO,
        source: str = "orchestrator",
        message: str = "",
        token_delta: str = "",
        payload: dict[str, Any] | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "task_id": task_id,
            "session_id": session_id,
            "status": int(status),
            "level": int(level),
            "source": source,
            "message": message,
            "token_delta": token_delta,
            "payload_json": json.dumps(payload or {}),
            "timestamp_ms": now_ms(),
        }
        if persist:
            await self._db.add_event(event)
        await self._queue.publish_event(event)
        for q in list(self._local_listeners):
            q.put_nowait(event)
        return event

    async def emit_approval_update(self, approval_row: dict[str, Any]) -> None:
        msg = {
            "__kind": "approval_update",
            "approval": approval_row,
            "timestamp_ms": now_ms(),
        }
        for q in list(self._local_listeners):
            q.put_nowait(msg)

    async def subscribe(
        self,
        task_id: str = "",
        session_id: str = "",
        include_approvals: bool = False,
    ) -> AsyncIterator[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._local_listeners.add(q)
        try:
            while True:
                item = await q.get()
                if item.get("__kind") == "approval_update":
                    if include_approvals:
                        yield item
                    continue
                if task_id and item.get("task_id") != task_id:
                    continue
                if session_id and item.get("session_id") != session_id:
                    continue
                yield item
        finally:
            self._local_listeners.discard(q)
