"""Async SQLite persistence layer for tasks, events, approvals, posts, and inbox."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
import aiosqlite

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    route INTEGER NOT NULL DEFAULT 0,
    provider INTEGER NOT NULL DEFAULT 0,
    model_override TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    require_approval INTEGER NOT NULL DEFAULT 0,
    status INTEGER NOT NULL DEFAULT 1,
    result_text TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    created_at_ms INTEGER NOT NULL,
    updated_at_ms INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL DEFAULT '',
    session_id TEXT NOT NULL DEFAULT '',
    status INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 2,
    source TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    token_delta TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    timestamp_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_events_task ON events(task_id);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    platform INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    preview_media_json TEXT NOT NULL DEFAULT '[]',
    status INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    created_at_ms INTEGER NOT NULL,
    resolved_at_ms INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS posts (
    post_id TEXT PRIMARY KEY,
    platform INTEGER NOT NULL DEFAULT 0,
    post_type TEXT NOT NULL DEFAULT 'photo',
    caption TEXT NOT NULL DEFAULT '',
    media_paths_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'draft',
    scheduled_at_iso TEXT NOT NULL DEFAULT '',
    remote_id TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    created_at_ms INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS inbox_items (
    item_id TEXT PRIMARY KEY,
    platform INTEGER NOT NULL DEFAULT 0,
    item_type TEXT NOT NULL DEFAULT 'comment',
    sender_name TEXT NOT NULL DEFAULT '',
    incoming_text TEXT NOT NULL DEFAULT '',
    context_text TEXT NOT NULL DEFAULT '',
    draft_reply TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at_ms INTEGER NOT NULL
);
"""


def now_ms() -> int:
    return int(time.time() * 1000)


class Database:
    """Thread-safe async SQLite wrapper with WAL mode enabled."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if self._path.parent and str(self._path.parent) != ".":
            self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self._path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA busy_timeout=5000;")
        await self._conn.executescript(_SCHEMA_SQL)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected.")
        return self._conn

    async def health_check(self) -> bool:
        try:
            async with self._db().execute("SELECT 1") as cur:
                row = await cur.fetchone()
                return bool(row and row[0] == 1)
        except Exception:
            return False

    async def create_task(self, task: dict[str, Any]) -> dict[str, Any]:
        ts = now_ms()
        record = {
            "task_id": task["task_id"],
            "session_id": task.get("session_id", ""),
            "text": task["text"],
            "route": int(task.get("route", 0)),
            "provider": int(task.get("provider", 0)),
            "model_override": task.get("model_override", ""),
            "attachments_json": json.dumps(task.get("attachment_paths", [])),
            "require_approval": 1 if task.get("require_approval") else 0,
            "status": int(task.get("status", 2)),
            "result_text": "",
            "error_message": "",
            "created_at_ms": ts,
            "updated_at_ms": ts,
        }
        cols = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        await self._db().execute(f"INSERT INTO tasks ({cols}) VALUES ({placeholders})", tuple(record.values()))
        await self._db().commit()
        return record

    async def update_task(self, task_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {"status", "result_text", "error_message"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        updates["updated_at_ms"] = now_ms()
        set_sql = ", ".join(f"{k} = ?" for k in updates)
        await self._db().execute(
            f"UPDATE tasks SET {set_sql} WHERE task_id = ?",
            (*updates.values(), task_id),
        )
        await self._db().commit()
        return await self.get_task(task_id)

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        async with self._db().execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def add_event(self, event: dict[str, Any]) -> None:
        await self._db().execute(
            """
            INSERT INTO events (event_id, task_id, session_id, status, level, source,
                                message, token_delta, payload_json, timestamp_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"], event.get("task_id", ""), event.get("session_id", ""),
                int(event.get("status", 0)), int(event.get("level", 2)), event.get("source", ""),
                event.get("message", ""), event.get("token_delta", ""),
                event.get("payload_json", "{}"), int(event.get("timestamp_ms", now_ms())),
            ),
        )
        await self._db().commit()

    async def list_events(
        self, task_id: str = "", session_id: str = "", since_timestamp_ms: int = 0, limit: int = 200
    ) -> list[dict[str, Any]]:
        clauses = ["timestamp_ms >= ?"]
        params: list[Any] = [int(since_timestamp_ms)]
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        params.append(max(1, min(1000, int(limit))))
        sql = f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY timestamp_ms ASC LIMIT ?"
        async with self._db().execute(sql, tuple(params)) as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def create_approval(self, item: dict[str, Any]) -> dict[str, Any]:
        ts = now_ms()
        record = {
            "approval_id": item["approval_id"],
            "task_id": item.get("task_id", ""),
            "kind": item.get("kind", "command"),
            "platform": int(item.get("platform", 0)),
            "summary": item.get("summary", ""),
            "payload_json": item.get("payload_json", "{}"),
            "preview_media_json": json.dumps(item.get("preview_media_paths", [])),
            "status": int(item.get("status", 1)),
            "note": "",
            "created_at_ms": ts,
            "resolved_at_ms": 0,
        }
        cols = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        await self._db().execute(f"INSERT INTO approvals ({cols}) VALUES ({placeholders})", tuple(record.values()))
        await self._db().commit()
        return record

    async def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        async with self._db().execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def list_approvals(self, status_filter: int = 0, limit: int = 50) -> list[dict[str, Any]]:
        if status_filter:
            sql = "SELECT * FROM approvals WHERE status = ? ORDER BY created_at_ms DESC LIMIT ?"
            params: tuple[Any, ...] = (int(status_filter), max(1, min(200, int(limit or 50))))
        else:
            sql = "SELECT * FROM approvals ORDER BY created_at_ms DESC LIMIT ?"
            params = (max(1, min(200, int(limit or 50))),)
        async with self._db().execute(sql, params) as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def resolve_approval(
        self, approval_id: str, status: int, edited_payload_json: str = "", note: str = ""
    ) -> dict[str, Any] | None:
        ts = now_ms()
        if edited_payload_json:
            await self._db().execute(
                "UPDATE approvals SET status=?, payload_json=?, note=?, resolved_at_ms=? WHERE approval_id=?",
                (int(status), edited_payload_json, note, ts, approval_id),
            )
        else:
            await self._db().execute(
                "UPDATE approvals SET status=?, note=?, resolved_at_ms=? WHERE approval_id=?",
                (int(status), note, ts, approval_id),
            )
        await self._db().commit()
        return await self.get_approval(approval_id)
