"""gRPC RPC handlers for social posts and unified inbox."""

from __future__ import annotations

import json
from ai_router import AIRouter
from modules.social.inbox import reply_inbox, sync_inbox
from orchestrator import db_social
from orchestrator.config import Settings
from orchestrator.db import Database
from orchestrator.generated import mission_control_pb2 as pb


def post_row_to_proto(row: dict) -> pb.SocialPost:
    try:
        media = json.loads(row.get("media_paths_json") or "[]")
    except Exception:
        media = []
    return pb.SocialPost(
        post_id=str(row["post_id"]),
        platform=int(row.get("platform", 0)),
        post_type=str(row.get("post_type", "photo")),
        caption=str(row.get("caption", "")),
        media_paths=[str(p) for p in media],
        status=str(row.get("status", "draft")),
        scheduled_at_iso=str(row.get("scheduled_at_iso", "")),
        remote_id=str(row.get("remote_id", "")),
        error_message=str(row.get("error_message", "")),
    )


def inbox_row_to_proto(row: dict) -> pb.InboxItem:
    return pb.InboxItem(
        item_id=str(row["item_id"]),
        platform=int(row.get("platform", 0)),
        item_type=str(row.get("item_type", "comment")),
        sender_name=str(row.get("sender_name", "")),
        incoming_text=str(row.get("incoming_text", "")),
        context_text=str(row.get("context_text", "")),
        draft_reply=str(row.get("draft_reply", "")),
        status=str(row.get("status", "pending")),
        created_at_ms=int(row.get("created_at_ms", 0)),
    )


async def handle_list_posts(db: Database, request: pb.ListPostsRequest) -> pb.ListPostsResponse:
    plat = 0 if request.platform == pb.SOCIAL_PLATFORM_ALL else int(request.platform)
    rows = await db_social.list_posts(db, platform=plat, limit=int(request.limit or 50))
    return pb.ListPostsResponse(posts=[post_row_to_proto(r) for r in rows])


async def handle_sync_inbox(
    db: Database, settings: Settings, request: pb.SyncInboxRequest
) -> pb.SyncInboxResponse:
    res = await sync_inbox(db, settings, platform=int(request.platform))
    return pb.SyncInboxResponse(
        fetched_count=int(res["fetched_count"]),
        new_count=int(res["new_count"]),
        errors=[str(e) for e in res["errors"]],
    )


async def handle_list_inbox(db: Database, request: pb.ListInboxRequest) -> pb.ListInboxResponse:
    plat = 0 if request.platform == pb.SOCIAL_PLATFORM_ALL else int(request.platform)
    rows = await db_social.list_inbox_items(
        db,
        platform=plat,
        status_filter=request.status_filter,
        limit=int(request.limit or 50),
    )
    return pb.ListInboxResponse(items=[inbox_row_to_proto(r) for r in rows])


async def handle_reply_inbox(
    db: Database,
    settings: Settings,
    ai_router: AIRouter,
    request: pb.ReplyInboxRequest,
) -> pb.ReplyInboxResponse:
    res = await reply_inbox(
        db,
        settings,
        ai_router,
        item_id=request.item_id,
        reply_all=bool(request.reply_all),
        platform=int(request.platform),
        custom_reply_text=request.custom_reply_text,
        auto_send=bool(request.auto_send),
    )
    return pb.ReplyInboxResponse(
        ok=bool(res["ok"]),
        processed_count=int(res["processed_count"]),
        errors=[str(e) for e in res["errors"]],
    )
