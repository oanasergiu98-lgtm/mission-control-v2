"""Conversation CRUD, file uploads, and SSE streaming 3-mode chat endpoint."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from ai_router.orchestrator import ExecutionMode, stream_orchestrated
from ai_router.types import AIMessage
from modules.antigravity_bridge import AntigravityBridge
from orchestrator import db_chat
from web_api.deps import get_container, require_web_auth

router = APIRouter(prefix="/api", tags=["chat"])
MAX_UPLOAD_BYTES = 15 * 1024 * 1024


class ConversationCreatePayload(BaseModel):
    domain_id: str = "social"
    title: str = "Chat nou"


class ConversationRenamePayload(BaseModel):
    title: str


class ChatStreamPayload(BaseModel):
    conversation_id: str = ""
    domain_id: str = "social"
    mode: ExecutionMode = ExecutionMode.DIRECT_GEMINI
    prompt: str
    attachments: list[dict] = []


@router.get("/conversations")
async def api_list_conversations(request: Request, _: str = Depends(require_web_auth)) -> dict:
    return {"conversations": await db_chat.list_conversations(get_container(request).db)}


@router.post("/conversations")
async def api_create_conversation(
    payload: ConversationCreatePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    conv = await db_chat.create_conversation(get_container(request).db, payload.domain_id, payload.title)
    return {"conversation": conv}


@router.patch("/conversations/{cid}")
async def api_rename_conversation(
    cid: str, payload: ConversationRenamePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    conv = await db_chat.rename_conversation(get_container(request).db, cid, payload.title)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversația nu există.")
    return {"conversation": conv}


@router.delete("/conversations/{cid}")
async def api_delete_conversation(cid: str, request: Request, _: str = Depends(require_web_auth)) -> dict:
    ok = await db_chat.delete_conversation(get_container(request).db, cid)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversația nu există.")
    return {"ok": True}


@router.get("/conversations/{cid}/messages")
async def api_list_messages(cid: str, request: Request, _: str = Depends(require_web_auth)) -> dict:
    return {"messages": await db_chat.list_messages(get_container(request).db, cid)}


@router.post("/upload")
async def api_upload(
    request: Request, file: UploadFile = File(...), _: str = Depends(require_web_auth)
) -> dict:
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Fișierul depășește limita de 15MB.")
    container = get_container(request)
    uploads_dir = Path(container.settings.sqlite_path).resolve().parent / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "upload.bin").name
    stored_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    dest = uploads_dir / stored_name
    dest.write_bytes(data)
    return {
        "filename": safe_name,
        "path": str(dest),
        "size_bytes": len(data),
        "mime_type": file.content_type or "application/octet-stream",
    }


@router.post("/chat/stream")
async def api_chat_stream(
    payload: ChatStreamPayload, request: Request, _: str = Depends(require_web_auth)
):
    prompt = payload.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Mesajul nu poate fi gol.")

    container = get_container(request)
    db = container.db
    cid = payload.conversation_id.strip()
    conv = await db_chat.get_conversation(db, cid) if cid else None
    if conv is None:
        conv = await db_chat.create_conversation(db, domain_id=payload.domain_id, title="Chat nou")
        cid = conv["conversation_id"]

    domain = await db_chat.get_domain(db, payload.domain_id or conv["domain_id"])
    domain_name = domain["name"] if domain else "General"
    domain_sys = domain["system_prompt"] if domain else ""

    prev_rows = await db_chat.list_messages(db, cid, limit=16)
    history = [
        AIMessage(role="assistant" if r["role"] == "assistant" else "user", content=r["content"])
        for r in prev_rows
        if r.get("content")
    ]

    await db_chat.add_message(
        db,
        {
            "conversation_id": cid,
            "role": "user",
            "content": prompt,
            "mode": payload.mode.value,
            "attachments": payload.attachments,
        },
    )

    if conv["title"] == "Chat nou":
        auto_title = (prompt[:44] + "…") if len(prompt) > 45 else prompt
        conv = await db_chat.rename_conversation(db, cid, auto_title) or conv

    attach_note = ""
    if payload.attachments:
        names = ", ".join(str(a.get("filename") or a.get("path") or "fișier") for a in payload.attachments)
        attach_note = f"[Fișiere atașate de utilizator: {names}]"

    async def _event_gen():
        init_evt = {"type": "meta", "conversation": conv, "mode": payload.mode.value}
        yield f"data: {json.dumps(init_evt, ensure_ascii=False)}\n\n"
        bridge = AntigravityBridge.from_env(model=container.settings.antigravity_model)
        async for evt in stream_orchestrated(
            container.ai_router,
            prompt=prompt,
            mode=payload.mode,
            domain_name=domain_name,
            domain_system_prompt=domain_sys,
            history=history,
            gemini_model=container.settings.gemini_model,
            grok_model=container.settings.xai_model,
            attachments_note=attach_note,
            antigravity_bridge=bridge,
            bridge_enabled=container.settings.antigravity_bridge_enabled,
        ):
            if evt.get("type") == "done":
                saved = await db_chat.add_message(
                    db,
                    {
                        "conversation_id": cid,
                        "role": "assistant",
                        "content": evt.get("full_text", ""),
                        "mode": payload.mode.value,
                        "provider_label": evt.get("provider_label", ""),
                        "model_used": evt.get("model", ""),
                        "optimized_prompt": evt.get("optimized_prompt", ""),
                    },
                )
                evt["message_id"] = saved["message_id"]
            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
