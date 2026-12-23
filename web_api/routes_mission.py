"""Mission Control live routes: RTX telemetry, screenshot, ComfyUI, approvals, social."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from modules.pc.control import control_comfyui, lock_pc
from modules.pc.screenshot import capture_screen_jpeg
from modules.pc.telemetry import collect_telemetry
from modules.social.approvals import execute_approved_item
from modules.social.inbox import sync_inbox
from orchestrator import db_social
from orchestrator.generated import mission_control_pb2 as pb
from web_api.deps import get_container, require_web_auth

router = APIRouter(prefix="/api/mission", tags=["mission"])


class ApprovalResolvePayload(BaseModel):
    decision: str  # "approve" | "reject"
    note: str = "Web UI"


@router.get("/telemetry")
async def api_telemetry(request: Request, _: str = Depends(require_web_auth)) -> dict:
    s = get_container(request).settings
    return await asyncio.to_thread(collect_telemetry, s, 0)


@router.get("/screenshot")
async def api_screenshot(_: str = Depends(require_web_auth)) -> Response:
    jpeg_bytes, _, _ = await asyncio.to_thread(capture_screen_jpeg, 1280, 75)
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.post("/comfy/{action}")
async def api_comfy_action(action: str, request: Request, _: str = Depends(require_web_auth)) -> dict:
    if action not in ("start", "stop", "interrupt", "free_vram"):
        raise HTTPException(status_code=400, detail="Acțiune ComfyUI invalidă.")
    s = get_container(request).settings
    return await asyncio.to_thread(control_comfyui, action, s)


@router.post("/lock")
async def api_lock_pc(_: str = Depends(require_web_auth)) -> dict:
    return await asyncio.to_thread(lock_pc)


@router.get("/approvals")
async def api_list_approvals(request: Request, _: str = Depends(require_web_auth)) -> dict:
    rows = await get_container(request).db.list_approvals(limit=50)
    return {"items": rows}


@router.post("/approvals/{approval_id}")
async def api_resolve_approval(
    approval_id: str, payload: ApprovalResolvePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    container = get_container(request)
    status = pb.APPROVAL_STATUS_APPROVED if payload.decision == "approve" else pb.APPROVAL_STATUS_REJECTED
    row = await container.db.resolve_approval(approval_id, status=status, note=payload.note)
    if row is None:
        raise HTTPException(status_code=404, detail="Aprobarea nu există.")
    result = None
    if status == pb.APPROVAL_STATUS_APPROVED and row.get("kind") in ("social_post", "shell_command"):
        result = await execute_approved_item(container.db, container.settings, row)
    return {"item": row, "execution": result}


@router.get("/posts")
async def api_list_posts(request: Request, _: str = Depends(require_web_auth)) -> dict:
    return {"posts": await db_social.list_posts(get_container(request).db, limit=50)}


@router.get("/inbox")
async def api_list_inbox(request: Request, _: str = Depends(require_web_auth)) -> dict:
    return {"items": await db_social.list_inbox_items(get_container(request).db, limit=50)}


@router.post("/inbox/sync")
async def api_sync_inbox(request: Request, _: str = Depends(require_web_auth)) -> dict:
    c = get_container(request)
    return await sync_inbox(c.db, c.settings, platform=pb.SOCIAL_PLATFORM_ALL)
