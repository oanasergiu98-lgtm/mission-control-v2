"""Domain (Gems) management and safe .env settings routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from ai_router import AIRouter
from orchestrator import db_chat
from orchestrator.config import save_env_settings
from web_api.deps import get_container, require_web_auth

router = APIRouter(prefix="/api", tags=["domains", "settings"])


class DomainCreatePayload(BaseModel):
    name: str
    icon: str = "✨"
    description: str = ""
    system_prompt: str = ""
    suggestions: list[str] = []


class DomainUpdatePayload(BaseModel):
    name: str | None = None
    icon: str | None = None
    description: str | None = None
    system_prompt: str | None = None
    suggestions: list[str] | None = None


class SettingsUpdatePayload(BaseModel):
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    gemini_stt_model: str | None = None
    xai_api_key: str | None = None
    xai_model: str | None = None
    xai_base_url: str | None = None


@router.get("/domains")
async def api_list_domains(request: Request, _: str = Depends(require_web_auth)) -> dict:
    container = get_container(request)
    return {"domains": await db_chat.list_domains(container.db)}


@router.post("/domains")
async def api_create_domain(
    payload: DomainCreatePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Numele domeniului este obligatoriu.")
    container = get_container(request)
    created = await db_chat.create_domain(container.db, payload.model_dump())
    return {"domain": created}


@router.put("/domains/{domain_id}")
async def api_update_domain(
    domain_id: str, payload: DomainUpdatePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    container = get_container(request)
    updated = await db_chat.update_domain(container.db, domain_id, **payload.model_dump(exclude_unset=True))
    if updated is None:
        raise HTTPException(status_code=404, detail="Domeniul nu există.")
    return {"domain": updated}


@router.get("/settings")
async def api_get_settings(request: Request, _: str = Depends(require_web_auth)) -> dict:
    s = get_container(request).settings
    return {
        "gemini_key_set": bool(s.gemini_api_key.strip()),
        "xai_key_set": bool(s.xai_api_key.strip()),
        "gemini_model": s.gemini_model,
        "gemini_stt_model": s.gemini_stt_model,
        "xai_model": s.xai_model,
        "xai_base_url": s.xai_base_url,
    }


@router.put("/settings")
async def api_update_settings(
    payload: SettingsUpdatePayload, request: Request, _: str = Depends(require_web_auth)
) -> dict:
    container = get_container(request)
    updates: dict[str, str] = {}
    if payload.gemini_api_key is not None and payload.gemini_api_key.strip():
        updates["GEMINI_API_KEY"] = payload.gemini_api_key.strip()
    if payload.xai_api_key is not None and payload.xai_api_key.strip():
        updates["XAI_API_KEY"] = payload.xai_api_key.strip()
    if payload.gemini_model is not None:
        updates["GEMINI_MODEL"] = payload.gemini_model.strip()
    if payload.gemini_stt_model is not None:
        updates["GEMINI_STT_MODEL"] = payload.gemini_stt_model.strip()
    if payload.xai_model is not None:
        updates["XAI_MODEL"] = payload.xai_model.strip()
    if payload.xai_base_url is not None and payload.xai_base_url.strip():
        updates["XAI_BASE_URL"] = payload.xai_base_url.strip()

    if updates:
        new_settings = save_env_settings(updates, env_path=container.env_path)
        container.settings = new_settings
        container.ai_router = AIRouter.from_settings(new_settings)

    s = container.settings
    return {
        "ok": True,
        "gemini_key_set": bool(s.gemini_api_key.strip()),
        "xai_key_set": bool(s.xai_api_key.strip()),
        "gemini_model": s.gemini_model,
        "gemini_stt_model": s.gemini_stt_model,
        "xai_model": s.xai_model,
        "xai_base_url": s.xai_base_url,
    }
