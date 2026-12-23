"""Permanent append-only chat archive and rolling long-term memory for 10,000+ message threads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from ai_router.router import AIRouter
from ai_router.types import AIMessage, AIRequest, ProviderName
from orchestrator.db import Database, now_ms

_MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation_memory (
    conversation_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL DEFAULT '',
    summarized_count INTEGER NOT NULL DEFAULT 0,
    updated_at_ms INTEGER NOT NULL
);
"""
MAX_SUMMARY_CHARS = 3000


async def init_memory_table(db: Database) -> None:
    await db._db().executescript(_MEMORY_SCHEMA)
    await db._db().commit()


def append_archive_message(archive_dir: Path, cid: str, msg: dict[str, Any]) -> Path:
    """Append a saved message as one JSONL line (permanent backup, never deletes or overwrites)."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    safe_cid = "".join(ch for ch in cid if ch.isalnum() or ch in ("_", "-")) or "default"
    path = archive_dir / f"{safe_cid}.jsonl"
    entry = {
        "message_id": msg.get("message_id", ""),
        "conversation_id": cid,
        "role": msg.get("role", ""),
        "content": msg.get("content", ""),
        "mode": msg.get("mode", ""),
        "provider_label": msg.get("provider_label", ""),
        "model_used": msg.get("model_used", ""),
        "created_at_ms": msg.get("created_at_ms", now_ms()),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


async def list_recent_messages(db: Database, cid: str, limit: int = 12) -> list[dict[str, Any]]:
    """Return the NEWEST `limit` messages in chronological order (fixes ASC LIMIT bug on long chats)."""
    async with db._db().execute(
        "SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY created_at_ms DESC LIMIT ?",
        (cid, int(limit)),
    ) as cur:
        rows = list(reversed(await cur.fetchall()))
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["attachments"] = json.loads(d.pop("attachments_json", "[]") or "[]")
        except Exception:
            d["attachments"] = []
        out.append(d)
    return out


async def _load_memory_row(db: Database, cid: str) -> tuple[str, int]:
    await init_memory_table(db)
    async with db._db().execute(
        "SELECT summary, summarized_count FROM conversation_memory WHERE conversation_id = ?",
        (cid,),
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        return "", 0
    return str(row[0] or ""), int(row[1] or 0)


def _deterministic_compact(existing: str, batch: list[dict[str, Any]]) -> str:
    notes = []
    for m in batch:
        role = "AI" if m.get("role") == "assistant" else "User"
        snippet = " ".join(str(m.get("content", "")).split())[:160]
        if snippet:
            notes.append(f"- {role}: {snippet}")
    merged = (existing.strip() + "\n" + "\n".join(notes)).strip() if existing.strip() else "\n".join(notes)
    return merged[-MAX_SUMMARY_CHARS:]


async def maybe_compact_memory(
    db: Database,
    router: AIRouter | None,
    cid: str,
    *,
    recent_keep: int = 10,
    batch_size: int = 6,
    gemini_model: str = "",
) -> str:
    """Fold older unsummarized messages into persistent rolling memory; never deletes rows."""
    summary, summarized_count = await _load_memory_row(db, cid)
    async with db._db().execute(
        "SELECT COUNT(*) FROM chat_messages WHERE conversation_id = ?",
        (cid,),
    ) as cur:
        total = int((await cur.fetchone())[0])

    available_to_fold = total - recent_keep - summarized_count
    if available_to_fold < batch_size:
        return summary

    async with db._db().execute(
        "SELECT role, content FROM chat_messages WHERE conversation_id = ? "
        "ORDER BY created_at_ms ASC LIMIT ? OFFSET ?",
        (cid, int(available_to_fold), int(summarized_count)),
    ) as cur:
        batch = [dict(r) for r in await cur.fetchall()]
    if not batch:
        return summary

    transcript = "\n".join(
        f"{'Antigravity' if m['role'] == 'assistant' else 'Utilizator'}: {str(m['content'])[:400]}"
        for m in batch
        if str(m.get("content") or "").strip()
    )

    new_summary = ""
    if router is not None:
        req = AIRequest(
            prompt=(
                "Actualizează rezumatul de memorie pe termen lung pentru această conversație.\n"
                "Păstrează fapte importante, preferințe, căi de fișiere, decizii, LoRA/ComfyUI și task-uri.\n"
                "Fii concis (max 15 bullet-uri scurte, sub 2500 caractere).\n\n"
                f"Rezumat anterior:\n{summary or '(gol)'}\n\n"
                f"Mesaje noi de integrat:\n{transcript}"
            ),
            provider=ProviderName.GEMINI,
            model_override=gemini_model.strip(),
        )
        if router.is_request_configured(req):
            try:
                resp = await router.generate(req)
                new_summary = (resp.text or "").strip()[:MAX_SUMMARY_CHARS]
            except Exception:
                new_summary = ""

    if not new_summary:
        new_summary = _deterministic_compact(summary, batch)

    new_count = summarized_count + len(batch)
    await db._db().execute(
        """
        INSERT INTO conversation_memory (conversation_id, summary, summarized_count, updated_at_ms)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(conversation_id) DO UPDATE SET
            summary = excluded.summary,
            summarized_count = excluded.summarized_count,
            updated_at_ms = excluded.updated_at_ms
        """,
        (cid, new_summary, new_count, now_ms()),
    )
    await db._db().commit()
    return new_summary


def format_memory_prompt(
    prompt: str,
    summary: str,
    history: list[AIMessage],
    max_chars: int = 3800,
) -> str:
    """Combine long-term rolling summary + latest recent messages + current user request."""
    parts: list[str] = []
    if summary.strip():
        parts.append(f"[Memorie permanentă pe termen lung]\n{summary.strip()[:2200]}")
    recent = [m for m in history[-10:] if m.content.strip()]
    if recent:
        lines = [
            f"{'Antigravity' if m.role == 'assistant' else 'Utilizator'}: {m.content.strip()[:450]}"
            for m in recent
        ]
        parts.append("[Ultimele mesaje recente]\n" + "\n".join(lines)[-1600:])
    if not parts:
        return prompt
    header = "\n\n".join(parts)[-max_chars:]
    return f"{header}\n\n[Cererea nouă]\n{prompt}"
