"""Official Fanvue Public API client: OAuth 2.0 + PKCE, posts, and chats."""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import secrets
import time
import uuid
from typing import TYPE_CHECKING
from urllib.parse import urlencode
import requests
from modules.pc.guardrails import resolve_safe_path

if TYPE_CHECKING:
    from orchestrator.config import Settings

FANVUE_API_BASE = "https://api.fanvue.com"
FANVUE_AUTH_URL = "https://auth.fanvue.com/oauth2/auth"
FANVUE_SCOPES = "openid offline_access read:self read:chat write:chat read:post write:post write:media"
_PKCE_STATES: dict[str, dict] = {}


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def is_fanvue_configured(settings: Settings) -> bool:
    return bool(settings.fanvue_access_token.strip())


def start_oauth_flow(settings: Settings, redirect_uri: str) -> str:
    """Build Fanvue OAuth 2.0 + PKCE authorization URL."""
    client_id = settings.fanvue_client_id.strip()
    if not client_id:
        raise ValueError("FANVUE_CLIENT_ID lipsește. Configurează-l în .env.")
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .decode("ascii")
        .rstrip("=")
    )
    state = secrets.token_urlsafe(24)
    _PKCE_STATES[state] = {"verifier": verifier, "redirect_uri": redirect_uri, "ts": time.time()}
    qs = urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": FANVUE_SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    return f"{FANVUE_AUTH_URL}?{qs}"


def _fanvue_request(settings: Settings, method: str, path: str, **kwargs) -> requests.Response:
    headers = {
        "Authorization": f"Bearer {settings.fanvue_access_token.strip()}",
        "X-Fanvue-API-Version": (settings.fanvue_api_version or "2025-06-26").strip(),
    }
    headers.update(kwargs.pop("headers", {}))
    timeout = kwargs.pop("timeout", 30)
    return requests.request(method, f"{FANVUE_API_BASE}{path}", headers=headers, timeout=timeout, **kwargs)


def verify_fanvue_account(settings: Settings) -> dict:
    if not is_fanvue_configured(settings):
        return {"ok": False, "configured": False, "error": "FANVUE_ACCESS_TOKEN lipsește."}
    try:
        r = _fanvue_request(settings, "GET", "/users/me")
        data = _safe_json(r)
        if not r.ok:
            return {"ok": False, "configured": True, "error": data.get("message") or r.text[:250]}
        return {"ok": True, "configured": True, "account": data}
    except Exception as exc:
        return {"ok": False, "configured": True, "error": str(exc)}


def _upload_media(settings: Settings, file_path: str) -> str:
    p = resolve_safe_path(file_path, settings)
    if not p.exists():
        raise FileNotFoundError(f"Fișier lipsă: {p}")
    mime, _ = mimetypes.guess_type(str(p))
    mime = mime or "application/octet-stream"
    file_bytes = p.read_bytes()
    r = _fanvue_request(settings, "POST", "/media/uploads", files={"file": (p.name, file_bytes, mime)}, timeout=90)
    data = _safe_json(r)
    if not r.ok:
        raise RuntimeError(data.get("message") or r.text[:250])
    media_uuid = data.get("uuid") or data.get("mediaUuid") or data.get("id")
    upload_url = data.get("uploadUrl")
    if upload_url:
        put_r = requests.put(upload_url, data=file_bytes, headers={"Content-Type": mime}, timeout=120)
        if not put_r.ok:
            raise RuntimeError(f"Eroare upload S3 Fanvue: HTTP {put_r.status_code}")
    if not media_uuid:
        raise RuntimeError("Fanvue nu a returnat media UUID.")
    return str(media_uuid)


def publish_to_fanvue(
    settings: Settings,
    media_paths: list[str],
    caption: str,
    audience: str = "subscribers",
    price_cents: int = 0,
) -> dict:
    """Create a Fanvue post or simulate in dry-run mode when unconfigured."""
    for raw in media_paths:
        if not resolve_safe_path(raw, settings).exists():
            raise FileNotFoundError(f"Fișier lipsă: {raw}")

    if not is_fanvue_configured(settings):
        return {
            "ok": True,
            "dry_run": True,
            "remote_id": f"fv_dryrun_{uuid.uuid4().hex[:8]}",
            "note": "Simulare Fanvue (DEMO): configurează FANVUE_ACCESS_TOKEN în .env.",
        }

    media_uuids = [_upload_media(settings, p) for p in media_paths]
    payload: dict = {
        "text": caption or "",
        "audience": audience if audience in ("subscribers", "followers-and-subscribers") else "subscribers",
    }
    if media_uuids:
        payload["mediaUuids"] = media_uuids
    if price_cents and int(price_cents) > 0:
        payload["price"] = int(price_cents)
    r = _fanvue_request(settings, "POST", "/posts", json=payload)
    data = _safe_json(r)
    if not r.ok:
        raise RuntimeError(data.get("message") or data.get("error") or r.text[:250])
    return {"ok": True, "dry_run": False, "remote_id": str(data.get("uuid") or data.get("id") or "")}


def fetch_fanvue_messages(settings: Settings, limit_chats: int = 20) -> list[dict]:
    if not is_fanvue_configured(settings):
        return []
    me = _fanvue_request(settings, "GET", "/users/me")
    creator_uuid = str((_safe_json(me).get("uuid") or _safe_json(me).get("id") or "")) if me.ok else ""
    r = _fanvue_request(settings, "GET", "/chats", params={"filter": "unread", "size": limit_chats})
    if not r.ok:
        return []
    raw = _safe_json(r)
    chats = raw.get("data") if isinstance(raw, dict) else raw
    items: list[dict] = []
    for chat in (chats if isinstance(chats, list) else [])[:limit_chats]:
        user = chat.get("user") or {}
        fan_uuid = str(user.get("uuid") or chat.get("userUuid") or chat.get("uuid") or "")
        if not fan_uuid:
            continue
        mr = _fanvue_request(settings, "GET", f"/chats/{fan_uuid}/messages", params={"size": 6})
        msgs = (_safe_json(mr).get("data") or []) if mr.ok else []
        if not msgs:
            continue
        latest = msgs[0]
        sender_uuid = str(latest.get("senderUuid") or (latest.get("sender") or {}).get("uuid") or "")
        if creator_uuid and sender_uuid == creator_uuid:
            continue
        text = str(latest.get("text") or latest.get("content") or "").strip()
        if not text:
            continue
        items.append({
            "item_id": f"fv_chat:{fan_uuid}:{latest.get('uuid') or latest.get('id') or uuid.uuid4().hex[:6]}",
            "platform": 3,
            "item_type": "chat",
            "sender_name": str(user.get("displayName") or user.get("handle") or "Fan Fanvue"),
            "incoming_text": text,
            "context_text": "Fanvue Chat",
        })
    return items


def reply_fanvue_message(settings: Settings, user_uuid: str, text: str) -> dict:
    if not is_fanvue_configured(settings):
        return {"ok": True, "dry_run": True, "remote_id": f"fv_msg_dry_{uuid.uuid4().hex[:6]}"}
    r = _fanvue_request(settings, "POST", f"/chats/{user_uuid}/messages", json={"text": text})
    data = _safe_json(r)
    if not r.ok:
        raise RuntimeError(data.get("message") or data.get("error") or r.text[:250])
    return {"ok": True, "dry_run": False, "remote_id": str(data.get("uuid") or data.get("id") or "")}
