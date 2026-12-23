"""SQLite persistence for Gemini-style Web UI domains, conversations, and messages."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
from orchestrator.db import Database, now_ms
from orchestrator.db_chat_seed import DEFAULT_DOMAINS

_CHAT_SCHEMA = """
CREATE TABLE IF NOT EXISTS domains (
    domain_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT 'sparkles',
    description TEXT NOT NULL DEFAULT '',
    system_prompt TEXT NOT NULL DEFAULT '',
    suggestions_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    domain_id TEXT NOT NULL DEFAULT 'social',
    title TEXT NOT NULL DEFAULT 'Chat nou',
    created_at_ms INTEGER NOT NULL,
    updated_at_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conv_updated ON conversations(updated_at_ms DESC);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT '',
    provider_label TEXT NOT NULL DEFAULT '',
    model_used TEXT NOT NULL DEFAULT '',
    optimized_prompt TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    created_at_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON chat_messages(conversation_id, created_at_ms ASC);
"""


def _group_label(ts_ms: int) -> str:
    now = datetime.now(timezone.utc).date()
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).date()
    diff = (now - dt).days
    if diff <= 0:
        return "Azi"
    if diff == 1:
        return "Ieri"
    if diff <= 7:
        return "Ultimele 7 zile"
    return "Mai vechi"


async def init_chat_tables(db: Database) -> None:
    await db._db().executescript(_CHAT_SCHEMA)
    async with db._db().execute("SELECT COUNT(*) FROM domains") as cur:
        count = int((await cur.fetchone())[0])
    if count == 0:
        for d in DEFAULT_DOMAINS:
            await db._db().execute(
                """
                INSERT INTO domains (domain_id, name, icon, description, system_prompt, suggestions_json, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (d["domain_id"], d["name"], d["icon"], d["description"], d["system_prompt"], json.dumps(d["suggestions"]), d["sort_order"]),
            )
    await db._db().commit()


def _parse_domain(row: Any) -> dict[str, Any]:
    data = dict(row)
    try:
        data["suggestions"] = json.loads(data.pop("suggestions_json", "[]") or "[]")
    except Exception:
        data["suggestions"] = []
    return data


async def list_domains(db: Database) -> list[dict[str, Any]]:
    async with db._db().execute("SELECT * FROM domains ORDER BY sort_order ASC, name ASC") as cur:
        return [_parse_domain(r) for r in await cur.fetchall()]


async def get_domain(db: Database, domain_id: str) -> dict[str, Any] | None:
    async with db._db().execute("SELECT * FROM domains WHERE domain_id = ?", (domain_id,)) as cur:
        row = await cur.fetchone()
        return _parse_domain(row) if row else None


async def create_domain(db: Database, data: dict[str, Any]) -> dict[str, Any]:
    did = str(data.get("domain_id") or f"dom_{uuid.uuid4().hex[:8]}")
    suggestions = list(data.get("suggestions") or [])
    await db._db().execute(
        """
        INSERT INTO domains (domain_id, name, icon, description, system_prompt, suggestions_json, sort_order)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (did, str(data["name"]), str(data.get("icon") or "✨"), str(data.get("description") or ""), str(data.get("system_prompt") or ""), json.dumps(suggestions), int(data.get("sort_order") or 99)),
    )
    await db._db().commit()
    return await get_domain(db, did)  # type: ignore[return-value]


async def update_domain(db: Database, domain_id: str, **fields: Any) -> dict[str, Any] | None:
    updates: dict[str, Any] = {}
    for k in ("name", "icon", "description", "system_prompt"):
        if k in fields and fields[k] is not None:
            updates[k] = str(fields[k])
    if "suggestions" in fields and fields["suggestions"] is not None:
        updates["suggestions_json"] = json.dumps(list(fields["suggestions"]))
    if updates:
        set_sql = ", ".join(f"{k} = ?" for k in updates)
        await db._db().execute(f"UPDATE domains SET {set_sql} WHERE domain_id = ?", (*updates.values(), domain_id))
        await db._db().commit()
    return await get_domain(db, domain_id)


async def create_conversation(db: Database, domain_id: str = "social", title: str = "Chat nou") -> dict[str, Any]:
    cid = f"conv_{uuid.uuid4().hex[:10]}"
    ts = now_ms()
    await db._db().execute(
        "INSERT INTO conversations (conversation_id, domain_id, title, created_at_ms, updated_at_ms) VALUES (?, ?, ?, ?, ?)",
        (cid, domain_id, title.strip() or "Chat nou", ts, ts),
    )
    await db._db().commit()
    return await get_conversation(db, cid)  # type: ignore[return-value]


async def get_conversation(db: Database, cid: str) -> dict[str, Any] | None:
    async with db._db().execute("SELECT * FROM conversations WHERE conversation_id = ?", (cid,)) as cur:
        row = await cur.fetchone()
        if not row:
            return None
        item = dict(row)
        item["group"] = _group_label(item["updated_at_ms"])
        return item


async def list_conversations(db: Database, limit: int = 100) -> list[dict[str, Any]]:
    async with db._db().execute("SELECT * FROM conversations ORDER BY updated_at_ms DESC LIMIT ?", (int(limit),)) as cur:
        items = []
        for r in await cur.fetchall():
            d = dict(r)
            d["group"] = _group_label(d["updated_at_ms"])
            items.append(d)
        return items


async def rename_conversation(db: Database, cid: str, title: str) -> dict[str, Any] | None:
    await db._db().execute(
        "UPDATE conversations SET title = ?, updated_at_ms = ? WHERE conversation_id = ?",
        (title.strip() or "Chat nou", now_ms(), cid),
    )
    await db._db().commit()
    return await get_conversation(db, cid)


async def delete_conversation(db: Database, cid: str) -> bool:
    await db._db().execute("DELETE FROM chat_messages WHERE conversation_id = ?", (cid,))
    cur = await db._db().execute("DELETE FROM conversations WHERE conversation_id = ?", (cid,))
    await db._db().commit()
    return cur.rowcount > 0


async def add_message(db: Database, msg: dict[str, Any]) -> dict[str, Any]:
    mid = f"msg_{uuid.uuid4().hex[:12]}"
    ts = now_ms()
    record = {
        "message_id": mid,
        "conversation_id": str(msg["conversation_id"]),
        "role": str(msg["role"]),
        "content": str(msg.get("content", "")),
        "mode": str(msg.get("mode", "")),
        "provider_label": str(msg.get("provider_label", "")),
        "model_used": str(msg.get("model_used", "")),
        "optimized_prompt": str(msg.get("optimized_prompt", "")),
        "attachments_json": json.dumps(list(msg.get("attachments") or [])),
        "created_at_ms": ts,
    }
    cols = ", ".join(record.keys())
    ph = ", ".join("?" for _ in record)
    await db._db().execute(f"INSERT INTO chat_messages ({cols}) VALUES ({ph})", tuple(record.values()))
    await db._db().execute("UPDATE conversations SET updated_at_ms = ? WHERE conversation_id = ?", (ts, record["conversation_id"]))
    await db._db().commit()
    record["attachments"] = list(msg.get("attachments") or [])
    record.pop("attachments_json", None)
    return record


async def list_messages(db: Database, cid: str, limit: int = 200) -> list[dict[str, Any]]:
    async with db._db().execute(
        "SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY created_at_ms ASC LIMIT ?",
        (cid, int(limit)),
    ) as cur:
        out = []
        for r in await cur.fetchall():
            d = dict(r)
            try:
                d["attachments"] = json.loads(d.pop("attachments_json", "[]") or "[]")
            except Exception:
                d["attachments"] = []
            out.append(d)
        return out
