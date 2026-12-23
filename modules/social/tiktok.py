"""Official TikTok Content Posting API client with safe dry-run mode."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import TYPE_CHECKING
import requests
from modules.pc.guardrails import resolve_safe_path

if TYPE_CHECKING:
    from orchestrator.config import Settings


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def is_tiktok_configured(settings: Settings) -> bool:
    return bool(settings.tiktok_access_token.strip())


def verify_tiktok_account(settings: Settings) -> dict:
    tok = settings.tiktok_access_token.strip()
    if not tok:
        return {"ok": False, "configured": False, "error": "TIKTOK_ACCESS_TOKEN lipsește."}
    try:
        r = requests.get(
            "https://open.tiktokapis.com/v2/user/info/",
            headers={"Authorization": f"Bearer {tok}"},
            params={"fields": "open_id,display_name,avatar_url"},
            timeout=15,
        )
        data = _safe_json(r)
        user = (data.get("data") or {}).get("user")
        if r.ok and user:
            return {"ok": True, "configured": True, "display_name": user.get("display_name", "TikTok")}
        return {"ok": False, "configured": True, "error": (data.get("error") or {}).get("message") or r.text[:240]}
    except Exception as exc:
        return {"ok": False, "configured": True, "error": str(exc)}


def publish_to_tiktok(settings: Settings, media_paths: list[str], caption: str) -> dict:
    """Publish video/photo via TikTok Content Posting API or dry-run when unconfigured."""
    if not media_paths:
        raise ValueError("TikTok necesită cel puțin un videoclip sau o poză.")
    resolved: list[Path] = []
    for raw in media_paths:
        p = resolve_safe_path(raw, settings)
        if not p.exists():
            raise FileNotFoundError(f"Fișier lipsă: {p}")
        resolved.append(p)

    if not is_tiktok_configured(settings):
        return {
            "ok": True,
            "dry_run": True,
            "remote_id": f"dry_tt_{uuid.uuid4().hex[:8]}",
            "note": "Simulare TikTok (DEMO): configurează TIKTOK_ACCESS_TOKEN în .env.",
        }

    tok = settings.tiktok_access_token.strip()
    fpath = resolved[0]
    size = fpath.stat().st_size
    init_body = {
        "post_info": {"title": (caption or "")[:2200], "privacy_level": "PUBLIC_TO_EVERYONE"},
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": size,
            "chunk_size": size,
            "total_chunk_count": 1,
        },
    }
    r = requests.post(
        "https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"},
        json=init_body,
        timeout=30,
    )
    data = _safe_json(r)
    err_obj = data.get("error") or {}
    if not r.ok or err_obj.get("code") not in (None, "ok"):
        raise RuntimeError(err_obj.get("message") or r.text[:250])

    up_url = (data.get("data") or {}).get("upload_url", "")
    pub_id = (data.get("data") or {}).get("publish_id", f"tt_{uuid.uuid4().hex[:8]}")
    if up_url:
        put_r = requests.put(
            up_url,
            data=fpath.read_bytes(),
            headers={
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes 0-{size - 1}/{size}",
                "Content-Length": str(size),
            },
            timeout=180,
        )
        if not put_r.ok:
            raise RuntimeError(f"Eroare upload TikTok: HTTP {put_r.status_code}")

    return {"ok": True, "dry_run": False, "remote_id": str(pub_id)}
