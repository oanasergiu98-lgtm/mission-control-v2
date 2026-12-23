"""Official Meta Instagram Graph API client for publishing, comments, and DMs."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING
import requests
from modules.pc.guardrails import classify_media, resolve_safe_path

if TYPE_CHECKING:
    from orchestrator.config import Settings


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def is_ig_configured(settings: Settings) -> bool:
    return bool(settings.ig_user_id.strip() and settings.ig_access_token.strip())


def _graph_base(settings: Settings) -> str:
    ver = (settings.ig_graph_version or "v22.0").strip()
    return f"https://graph.facebook.com/{ver}"


def verify_instagram_account(settings: Settings) -> dict:
    if not is_ig_configured(settings):
        return {"ok": False, "configured": False, "error": "IG_USER_ID sau IG_ACCESS_TOKEN lipsesc."}
    try:
        r = requests.get(
            f"{_graph_base(settings)}/{settings.ig_user_id.strip()}",
            params={"fields": "id,username,account_type,media_count", "access_token": settings.ig_access_token.strip()},
            timeout=20,
        )
        data = _safe_json(r)
        if not r.ok or "error" in data:
            return {"ok": False, "configured": True, "error": (data.get("error") or {}).get("message") or r.text[:250]}
        return {"ok": True, "configured": True, "account": data}
    except Exception as exc:
        return {"ok": False, "configured": True, "error": str(exc)}


def _create_container(settings: Settings, params: dict) -> str:
    payload = {**params, "access_token": settings.ig_access_token.strip()}
    r = requests.post(f"{_graph_base(settings)}/{settings.ig_user_id.strip()}/media", data=payload, timeout=30)
    data = _safe_json(r)
    if not r.ok or "id" not in data:
        raise RuntimeError((data.get("error") or {}).get("message") or r.text[:250])
    return str(data["id"])


def _poll_container(settings: Settings, creation_id: str, timeout: int = 120) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = requests.get(
            f"{_graph_base(settings)}/{creation_id}",
            params={"fields": "status_code,status", "access_token": settings.ig_access_token.strip()},
            timeout=20,
        )
        data = _safe_json(r)
        status = data.get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container error: {data}")
        time.sleep(3)
    raise RuntimeError("Timeout așteptând procesarea media pe Instagram.")


def _publish_container(settings: Settings, creation_id: str) -> str:
    r = requests.post(
        f"{_graph_base(settings)}/{settings.ig_user_id.strip()}/media_publish",
        data={"creation_id": creation_id, "access_token": settings.ig_access_token.strip()},
        timeout=30,
    )
    data = _safe_json(r)
    if not r.ok or "id" not in data:
        raise RuntimeError((data.get("error") or {}).get("message") or r.text[:250])
    return str(data["id"])


def publish_to_instagram(settings: Settings, post_type: str, media_paths: list[str], caption: str) -> dict:
    """Publish photo/reel/story/carousel via official Graph API or safe dry-run."""
    if not media_paths:
        raise ValueError("Adaugă cel puțin o poză sau un video.")
    resolved = []
    for raw in media_paths:
        p = resolve_safe_path(raw, settings)
        if not p.exists():
            raise FileNotFoundError(f"Fișier lipsă: {p}")
        resolved.append((p, classify_media(p)))

    if not is_ig_configured(settings):
        return {
            "ok": True,
            "dry_run": True,
            "remote_id": f"ig_dryrun_{uuid.uuid4().hex[:8]}",
            "note": "Simulare Instagram (DEMO): configurează IG_USER_ID și IG_ACCESS_TOKEN în .env.",
        }

    base_url = settings.public_base_url.strip().rstrip("/")
    if not base_url.startswith("https://"):
        raise ValueError("PUBLIC_BASE_URL HTTPS este necesar pentru publicarea reală prin Graph API.")

    media_url = f"{base_url}/{resolved[0][0].name}"
    ptype = (post_type or "photo").lower().strip()
    if ptype == "reel" or resolved[0][1] == "video":
        cid = _create_container(settings, {"media_type": "REELS", "video_url": media_url, "caption": caption})
        _poll_container(settings, cid, timeout=180)
    elif ptype == "story":
        cid = _create_container(settings, {"media_type": "STORIES", "image_url": media_url})
        _poll_container(settings, cid)
    else:
        cid = _create_container(settings, {"image_url": media_url, "caption": caption})
        _poll_container(settings, cid)
    return {"ok": True, "dry_run": False, "remote_id": _publish_container(settings, cid)}


def fetch_instagram_comments(settings: Settings, limit_posts: int = 5) -> list[dict]:
    if not is_ig_configured(settings):
        return []
    uid, tok = settings.ig_user_id.strip(), settings.ig_access_token.strip()
    r = requests.get(f"{_graph_base(settings)}/{uid}/media", params={"fields": "id,caption", "limit": limit_posts, "access_token": tok}, timeout=20)
    items: list[dict] = []
    for m in (_safe_json(r).get("data") or []) if r.ok else []:
        cr = requests.get(
            f"{_graph_base(settings)}/{m['id']}/comments",
            params={"fields": "id,text,username,replies{id,from}", "limit": 20, "access_token": tok},
            timeout=20,
        )
        if not cr.ok:
            continue
        for c in _safe_json(cr).get("data") or []:
            reps = (c.get("replies") or {}).get("data") or []
            if any((rep.get("from") or {}).get("id") == uid for rep in reps):
                continue
            items.append({
                "item_id": f"ig_cmt:{c['id']}",
                "platform": 1,
                "item_type": "comment",
                "sender_name": str(c.get("username") or "Fan IG"),
                "incoming_text": str(c.get("text") or ""),
                "context_text": f"Comentariu la postare: {(m.get('caption') or '')[:120]}",
            })
    return items


def reply_instagram_comment(settings: Settings, comment_id: str, text: str) -> dict:
    if not is_ig_configured(settings):
        return {"ok": True, "dry_run": True, "remote_id": f"ig_cmt_dry_{uuid.uuid4().hex[:6]}"}
    r = requests.post(
        f"{_graph_base(settings)}/{comment_id}/replies",
        data={"message": text, "access_token": settings.ig_access_token.strip()},
        timeout=20,
    )
    data = _safe_json(r)
    if not r.ok or "error" in data:
        raise RuntimeError((data.get("error") or {}).get("message") or r.text[:250])
    return {"ok": True, "dry_run": False, "remote_id": str(data.get("id", ""))}


def _within_24h(iso_ts: str | None) -> bool:
    if not iso_ts:
        return True
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).total_seconds() < 23.5 * 3600
    except Exception:
        return True


def fetch_instagram_dms(settings: Settings, limit_convs: int = 15) -> list[dict]:
    if not is_ig_configured(settings):
        return []
    uid, tok = settings.ig_user_id.strip(), settings.ig_access_token.strip()
    r = requests.get(f"{_graph_base(settings)}/{uid}/conversations", params={"platform": "instagram", "limit": limit_convs, "access_token": tok}, timeout=20)
    if not r.ok:
        return []
    items: list[dict] = []
    for conv in _safe_json(r).get("data") or []:
        mr = requests.get(
            f"{_graph_base(settings)}/{conv['id']}",
            params={"fields": "messages.limit(6){id,message,from,created_time}", "access_token": tok},
            timeout=20,
        )
        msgs = ((_safe_json(mr).get("messages") or {}).get("data") or []) if mr.ok else []
        if not msgs:
            continue
        latest = msgs[0]
        sender = latest.get("from") or {}
        if str(sender.get("id", "")) == uid or not _within_24h(latest.get("created_time")):
            continue
        items.append({
            "item_id": f"ig_dm:{sender.get('id', '')}:{latest['id']}",
            "platform": 1,
            "item_type": "dm",
            "sender_name": str(sender.get("username") or sender.get("name") or "User IG"),
            "incoming_text": str(latest.get("message") or ""),
            "context_text": "DM Instagram",
        })
    return items


def reply_instagram_dm(settings: Settings, recipient_id: str, text: str) -> dict:
    if not is_ig_configured(settings):
        return {"ok": True, "dry_run": True, "remote_id": f"ig_dm_dry_{uuid.uuid4().hex[:6]}"}
    r = requests.post(
        f"{_graph_base(settings)}/{settings.ig_user_id.strip()}/messages",
        json={"recipient": {"id": recipient_id}, "message": {"text": text}},
        params={"access_token": settings.ig_access_token.strip()},
        timeout=20,
    )
    data = _safe_json(r)
    if not r.ok or "error" in data:
        raise RuntimeError((data.get("error") or {}).get("message") or r.text[:250])
    return {"ok": True, "dry_run": False, "remote_id": str(data.get("message_id", ""))}
