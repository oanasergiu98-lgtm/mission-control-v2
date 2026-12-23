"""Executes approved Human-in-the-Loop items (social posts, shell commands)."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING
from modules.pc.control import execute_shell
from modules.social.fanvue import publish_to_fanvue
from modules.social.instagram import publish_to_instagram
from modules.social.tiktok import publish_to_tiktok
from orchestrator import db_social
from orchestrator.db import Database
from orchestrator.generated import mission_control_pb2 as pb

if TYPE_CHECKING:
    from orchestrator.config import Settings


async def execute_approved_item(db: Database, settings: Settings, approval_row: dict) -> dict:
    """Dispatch execution side-effects when an approval is approved."""
    kind = str(approval_row.get("kind") or "")
    try:
        payload = json.loads(approval_row.get("payload_json") or "{}")
    except Exception:
        payload = {}

    if kind == "social_post":
        platform = int(payload.get("platform") or approval_row.get("platform") or pb.SOCIAL_PLATFORM_INSTAGRAM)
        post_type = str(payload.get("post_type") or "photo")
        caption = str(payload.get("caption") or "")
        media_paths = [str(p) for p in (payload.get("media_paths") or [])]

        if platform == pb.SOCIAL_PLATFORM_TIKTOK:
            res = await asyncio.to_thread(publish_to_tiktok, settings, media_paths, caption)
        elif platform == pb.SOCIAL_PLATFORM_FANVUE:
            res = await asyncio.to_thread(
                publish_to_fanvue,
                settings,
                media_paths,
                caption,
                str(payload.get("audience") or "subscribers"),
                int(payload.get("price_cents") or 0),
            )
        else:
            res = await asyncio.to_thread(publish_to_instagram, settings, post_type, media_paths, caption)

        post = await db_social.create_post(
            db,
            {
                "platform": platform,
                "post_type": post_type,
                "caption": caption,
                "media_paths": media_paths,
                "status": "published",
                "remote_id": str(res.get("remote_id") or ""),
                "error_message": str(res.get("note") or ""),
            },
        )
        return {"ok": True, "kind": kind, "post_id": post["post_id"], "remote_id": post["remote_id"]}

    if kind == "shell_command":
        cmd = str(payload.get("command") or "")
        res = await asyncio.to_thread(execute_shell, cmd)
        return {"ok": bool(res.get("ok")), "kind": kind, **res}

    return {"ok": True, "kind": kind, "message": "Aprobare înregistrată."}
