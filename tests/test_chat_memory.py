"""Tests for permanent append-only chat archive and rolling long-term memory."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from ai_router import AIRouter, ProviderName
from ai_router.gemini_provider import GeminiProvider
from ai_router.types import AIMessage
from modules.chat_memory import (
    append_archive_message,
    format_memory_prompt,
    list_recent_messages,
    maybe_compact_memory,
)
from orchestrator import db_chat
from orchestrator.db import Database


class _FakeSummaryModels:
    async def generate_content(self, model: str, contents, config=None):
        return SimpleNamespace(
            text="- Utilizatorul preferă LoRA portret\n- ComfyUI: C:\\AI_Studio\\ComfyUI",
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=12),
        )


class _FailingModels:
    async def generate_content(self, model: str, contents, config=None):
        raise RuntimeError("429 RESOURCE_EXHAUSTED")


@pytest.mark.asyncio
async def test_archive_append_only_and_recent_messages(tmp_path: Path) -> None:
    archive_dir = tmp_path / "chat_archive"
    for i in range(5):
        p = append_archive_message(archive_dir, "conv_1", {"message_id": f"m{i}", "role": "user", "content": f"msg {i}"})
    lines = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 5
    assert lines[0]["content"] == "msg 0" and lines[-1]["content"] == "msg 4"

    db = Database(str(tmp_path / "mem.db"))
    await db.connect()
    try:
        await db_chat.init_chat_tables(db)
        conv = await db_chat.create_conversation(db, "media", "Test Lung")
        cid = conv["conversation_id"]
        for i in range(25):
            await db_chat.add_message(db, {"conversation_id": cid, "role": "user" if i % 2 == 0 else "assistant", "content": f"turn_{i}"})
        recent = await list_recent_messages(db, cid, limit=6)
        assert [r["content"] for r in recent] == [f"turn_{i}" for i in range(19, 25)]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_maybe_compact_memory_gemini_and_fallback_never_deletes(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "mem2.db"))
    await db.connect()
    try:
        await db_chat.init_chat_tables(db)
        conv = await db_chat.create_conversation(db, "pc_dev", "10k Test")
        cid = conv["conversation_id"]
        for i in range(20):
            await db_chat.add_message(db, {"conversation_id": cid, "role": "user", "content": f"decizie importanta #{i}"})

        gem_client = SimpleNamespace(aio=SimpleNamespace(models=_FakeSummaryModels()))
        router = AIRouter(providers={ProviderName.GEMINI: GeminiProvider("gk", model="test-gem", client=gem_client)})
        summary = await maybe_compact_memory(db, router, cid, recent_keep=10, batch_size=6, gemini_model="test-gem")
        assert "LoRA portret" in summary

        # Add more messages and force 429 fallback
        for i in range(20, 28):
            await db_chat.add_message(db, {"conversation_id": cid, "role": "user", "content": f"nota fallback #{i}"})
        fail_client = SimpleNamespace(aio=SimpleNamespace(models=_FailingModels()))
        fail_router = AIRouter(providers={ProviderName.GEMINI: GeminiProvider("gk", model="test-gem", client=fail_client)})
        summary2 = await maybe_compact_memory(db, fail_router, cid, recent_keep=10, batch_size=6, gemini_model="test-gem")
        assert "LoRA portret" in summary2
        assert "decizie importanta #10" in summary2

        # Never deletes a single row!
        async with db._db().execute("SELECT COUNT(*) FROM chat_messages WHERE conversation_id = ?", (cid,)) as cur:
            total = int((await cur.fetchone())[0])
        assert total == 28

        formatted = format_memory_prompt("fa poza noua", summary2, [AIMessage(role="user", content="ultimul mesaj")])
        assert "Memorie permanentă pe termen lung" in formatted
        assert "ultimul mesaj" in formatted
        assert "fa poza noua" in formatted
    finally:
        await db.close()
