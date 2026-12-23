"""Shared container and Bearer auth dependency for the Web API."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from pathlib import Path
from fastapi import HTTPException, Request
from ai_router import AIRouter
from orchestrator.config import Settings
from orchestrator.db import Database


@dataclass
class AppContainer:
    settings: Settings
    db: Database
    ai_router: AIRouter
    env_path: Path


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def _extract_token(request: Request) -> str:
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.query_params.get("token") or "").strip()


async def require_web_auth(request: Request) -> str:
    container = get_container(request)
    expected = (container.settings.grpc_auth_token or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="GRPC_AUTH_TOKEN lipsește din .env.")
    provided = _extract_token(request)
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Token de autentificare invalid sau lipsă.")
    return provided
