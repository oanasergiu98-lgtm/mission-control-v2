"""SQLite CRUD helpers for social posts and unified inbox items."""

from __future__ import annotations

import json
import uuid
from typing import Any
from orchestrator.db import Database, now_ms


async def create_post(db: Database, post: dict[str, Any]) -> dict[str, Any]:
    record = {
        "post_id": str(post.get("post_id") or f"post_{uuid.uuid4().hex[:10]}"),
        "platform": int(post.get("platform", 0)),
        "post_type": str(post.get("post_type", "photo")),
        "caption": str(post.get("caption", "")),
        "media_paths_json": json.dumps(list(post.get("media_paths") or [])),
        "status": str(post.get("status", "draft")),
        "scheduled_at_iso": str(post.get("scheduled_at_iso", "")),
        "remote_id": str(post.get("remote_id", "")),
        "error_message": str(post.get("error_message", "")),
        "created_at_ms": int(post.get("created_at_ms") or now_ms()),
    }
    cols = ", ".join(record.keys())
    placeholders = ", ".join("?" for _ in record)
    await db._db().execute(f"INSERT INTO posts ({cols}) VALUES ({placeholders})", tuple(record.values()))
    await db._db().commit()
    return record


async def update_post(db: Database, post_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {"caption", "status", "scheduled_at_iso", "remote_id", "error_message"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return await get_post(db, post_id)
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    await db._db().execute(
        f"UPDATE posts SET {set_sql} WHERE post_id = ?",
        (*updates.values(), post_id),
    )
    await db._db().commit()
    return await get_post(db, post_id)


async def get_post(db: Database, post_id: str) -> dict[str, Any] | None:
    async with db._db().execute("SELECT * FROM posts WHERE post_id = ?", (post_id,)) as cur:
        row = await cur.fetchone()
        return dict(row) if row else None


async def list_posts(db: Database, platform: int = 0, limit: int = 50) -> list[dict[str, Any]]:
    safe_limit = max(1, min(200, int(limit or 50)))
    if platform:
        sql = "SELECT * FROM posts WHERE platform = ? ORDER BY created_at_ms DESC LIMIT ?"
        params: tuple[Any, ...] = (int(platform), safe_limit)
    else:
        sql = "SELECT * FROM posts ORDER BY created_at_ms DESC LIMIT ?"
        params = (safe_limit,)
    async with db._db().execute(sql, params) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def upsert_inbox_item(db: Database, item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    item_id = str(item.get("item_id") or f"inb_{uuid.uuid4().hex[:10]}")
    existing = await get_inbox_item(db, item_id)
    if existing is not None:
        return existing, False
    record = {
        "item_id": item_id,
        "platform": int(item.get("platform", 0)),
        "item_type": str(item.get("item_type", "comment")),
        "sender_name": str(item.get("sender_name", "")),
        "incoming_text": str(item.get("incoming_text", "")),
        "context_text": str(item.get("context_text", "")),
        "draft_reply": str(item.get("draft_reply", "")),
        "status": str(item.get("status", "pending")),
        "created_at_ms": int(item.get("created_at_ms") or now_ms()),
    }
    cols = ", ".join(record.keys())
    placeholders = ", ".join("?" for _ in record)
    await db._db().execute(f"INSERT INTO inbox_items ({cols}) VALUES ({placeholders})", tuple(record.values()))
    await db._db().commit()
    return record, True


async def get_inbox_item(db: Database, item_id: str) -> dict[str, Any] | None:
    async with db._db().execute("SELECT * FROM inbox_items WHERE item_id = ?", (item_id,)) as cur:
        row = await cur.fetchone()
        return dict(row) if row else None


async def list_inbox_items(
    db: Database, platform: int = 0, status_filter: str = "", limit: int = 50
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if platform:
        clauses.append("platform = ?")
        params.append(int(platform))
    if status_filter.strip():
        clauses.append("status = ?")
        params.append(status_filter.strip())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(200, int(limit or 50))))
    sql = f"SELECT * FROM inbox_items {where_sql} ORDER BY created_at_ms DESC LIMIT ?"
    async with db._db().execute(sql, tuple(params)) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def update_inbox_item(db: Database, item_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {"draft_reply", "status"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return await get_inbox_item(db, item_id)
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    await db._db().execute(
        f"UPDATE inbox_items SET {set_sql} WHERE item_id = ?",
        (*updates.values(), item_id),
    )
    await db._db().commit()
    return await get_inbox_item(db, item_id)
