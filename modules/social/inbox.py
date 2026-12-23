"""Unified social inbox sync, demo seeding, AI drafting, and replies."""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING
from ai_router import AIRequest, AIRouter, TaskRole
from modules.social.fanvue import fetch_fanvue_messages, reply_fanvue_message
from modules.social.instagram import (
    fetch_instagram_comments,
    fetch_instagram_dms,
    reply_instagram_comment,
    reply_instagram_dm,
)
from orchestrator import db_social
from orchestrator.db import Database
from orchestrator.generated import mission_control_pb2 as pb

if TYPE_CHECKING:
    from orchestrator.config import Settings


async def sync_inbox(db: Database, settings: Settings, platform: int = 0) -> dict:
    """Pull unanswered IG comments/DMs and Fanvue chats into SQLite."""
    fetched: list[dict] = []
    errors: list[str] = []
    want_all = platform in (pb.SOCIAL_PLATFORM_UNSPECIFIED, pb.SOCIAL_PLATFORM_ALL)

    if want_all or platform == pb.SOCIAL_PLATFORM_INSTAGRAM:
        for label, fn in (("Instagram comments", fetch_instagram_comments), ("Instagram DMs", fetch_instagram_dms)):
            try:
                fetched.extend(await asyncio.to_thread(fn, settings))
            except Exception as exc:
                errors.append(f"{label}: {exc}")

    if want_all or platform == pb.SOCIAL_PLATFORM_FANVUE:
        try:
            fetched.extend(await asyncio.to_thread(fetch_fanvue_messages, settings))
        except Exception as exc:
            errors.append(f"Fanvue: {exc}")

    new_count = 0
    for item in fetched:
        _, created = await db_social.upsert_inbox_item(db, item)
        if created:
            new_count += 1
    return {"fetched_count": len(fetched), "new_count": new_count, "errors": errors}


async def seed_demo_inbox(db: Database) -> list[dict]:
    """Insert 3 realistic demo inbox entries for testing."""
    uid = uuid.uuid4().hex[:6]
    samples = [
        {
            "item_id": f"demo_ig_cmt_{uid}",
            "platform": pb.SOCIAL_PLATFORM_INSTAGRAM,
            "item_type": "comment",
            "sender_name": "andrei_fit",
            "incoming_text": "Super poza! Unde e făcută?",
            "context_text": "Comentariu la postare: Apus de seară",
            "status": "pending",
        },
        {
            "item_id": f"demo_ig_dm_{uid}",
            "platform": pb.SOCIAL_PLATFORM_INSTAGRAM,
            "item_type": "dm",
            "sender_name": "maria.style",
            "incoming_text": "Bună! Mai postezi ceva nou azi?",
            "context_text": "DM Instagram",
            "status": "pending",
        },
        {
            "item_id": f"demo_fv_chat_{uid}",
            "platform": pb.SOCIAL_PLATFORM_FANVUE,
            "item_type": "chat",
            "sender_name": "Alex_VIP",
            "incoming_text": "Hey! Loved your latest set!",
            "context_text": "Fanvue VIP Chat",
            "status": "pending",
        },
    ]
    rows: list[dict] = []
    for sample in samples:
        row, _ = await db_social.upsert_inbox_item(db, sample)
        rows.append(row)
    return rows


async def draft_reply(
    db: Database,
    settings: Settings,
    ai_router: AIRouter | None,
    item: dict,
    custom_text: str = "",
) -> str:
    clean = (custom_text or "").strip()
    if clean:
        await db_social.update_inbox_item(db, item["item_id"], draft_reply=clean, status="drafted")
        return clean

    req = AIRequest(
        role=TaskRole.INBOX,
        system_prompt=settings.reply_persona,
        prompt=(
            f"Scrie un răspuns scurt și natural pentru {item.get('sender_name', 'fan')}.\n"
            f"Mesaj primit: {item.get('incoming_text', '')}\n"
            f"Context: {item.get('context_text', '')}"
        ),
    )
    if ai_router is not None and ai_router.is_request_configured(req):
        resp = await ai_router.generate(req)
        reply = resp.text.strip()
    else:
        reply = f"Mulțumesc mult, {item.get('sender_name') or 'dragă'}! Revin curând cu noutăți."
    await db_social.update_inbox_item(db, item["item_id"], draft_reply=reply, status="drafted")
    return reply


async def _send_single_reply(settings: Settings, item: dict, reply_text: str) -> dict:
    item_id = str(item["item_id"])
    if item_id.startswith("demo_"):
        return {"ok": True, "dry_run": True}
    parts = item_id.split(":")
    if item["platform"] == pb.SOCIAL_PLATFORM_INSTAGRAM and item["item_type"] == "comment":
        comment_id = parts[1] if len(parts) > 1 else item_id
        return await asyncio.to_thread(reply_instagram_comment, settings, comment_id, reply_text)
    if item["platform"] == pb.SOCIAL_PLATFORM_INSTAGRAM and item["item_type"] == "dm":
        recipient_id = parts[1] if len(parts) > 1 else item_id
        return await asyncio.to_thread(reply_instagram_dm, settings, recipient_id, reply_text)
    if item["platform"] == pb.SOCIAL_PLATFORM_FANVUE:
        fan_uuid = parts[1] if len(parts) > 1 else item_id
        return await asyncio.to_thread(reply_fanvue_message, settings, fan_uuid, reply_text)
    raise ValueError(f"Tip inbox nesuportat: {item['platform']}/{item['item_type']}")


async def reply_inbox(
    db: Database,
    settings: Settings,
    ai_router: AIRouter | None,
    *,
    item_id: str = "",
    reply_all: bool = False,
    platform: int = 0,
    custom_reply_text: str = "",
    auto_send: bool = False,
) -> dict:
    errors: list[str] = []
    processed = 0

    if item_id.strip():
        one = await db_social.get_inbox_item(db, item_id.strip())
        if one is None:
            return {"ok": False, "processed_count": 0, "errors": [f"Item lipsă: {item_id}"]}
        targets = [one]
    elif reply_all:
        plat_filter = 0 if platform in (pb.SOCIAL_PLATFORM_UNSPECIFIED, pb.SOCIAL_PLATFORM_ALL) else platform
        targets = await db_social.list_inbox_items(db, platform=plat_filter, status_filter="pending", limit=50)
    else:
        return {"ok": False, "processed_count": 0, "errors": ["Specifică item_id sau reply_all=true."]}

    for item in targets:
        try:
            text = await draft_reply(db, settings, ai_router, item, custom_text=custom_reply_text)
            if auto_send:
                await _send_single_reply(settings, item, text)
                await db_social.update_inbox_item(db, item["item_id"], draft_reply=text, status="replied")
            processed += 1
        except Exception as exc:
            errors.append(f"{item['item_id']}: {exc}")

    return {"ok": len(errors) == 0, "processed_count": processed, "errors": errors}
