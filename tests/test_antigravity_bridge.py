"""Tests for the local Antigravity PC bridge and orchestrator routing."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from ai_router import AIRouter, ProviderName
from ai_router.gemini_provider import GeminiProvider
from ai_router.orchestrator import ExecutionMode, stream_orchestrated
from ai_router.types import AIMessage
from modules.antigravity_bridge import AntigravityBridge


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class _FakeHTTPClient:
    def __init__(self, brain_dir: Path) -> None:
        self.brain_dir = brain_dir
        self.calls: list[tuple[str, dict]] = []

    async def post(self, url: str, headers: dict, json: dict, timeout: float = 30.0):
        self.calls.append((url, json))
        if url.endswith("/CreateConversation"):
            cid = "ag_conv_123456"
            log_dir = self.brain_dir / cid / ".system_generated" / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            entries = [
                {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "hi"},
                {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Antigravity a executat comanda pe PC."},
            ]
            (log_dir / "transcript.jsonl").write_text(
                "\n".join(json_dumps(e) for e in entries) + "\n", encoding="utf-8"
            )
            return _FakeResponse({"conversation": {"id": cid}})
        if url.endswith("/UpdateConversation"):
            return _FakeResponse({"conversation": {"id": json.get("conversationId", "")}})
        return _FakeResponse({"conversation": {"id": "ag_conv_123456", "state": {"runState": "RUN_STATE_IDLE"}}})


def json_dumps(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False)


class _FakeGemModels:
    async def generate_content(self, model: str, contents, config=None):
        user_txt = contents[-1]["parts"][0]["text"]
        return SimpleNamespace(
            text=f"AG_PROMPT({user_txt})",
            usage_metadata=SimpleNamespace(prompt_token_count=3, candidates_token_count=4),
        )

    async def generate_content_stream(self, model: str, contents, config=None):
        async def _gen():
            yield SimpleNamespace(text="PLAIN_GEMINI_OK")

        return _gen()


@pytest.mark.asyncio
async def test_antigravity_bridge_execute_and_parse(tmp_path: Path) -> None:
    fake_http = _FakeHTTPClient(tmp_path)
    bridge = AntigravityBridge("127.0.0.1:9999", "csrf-tok", model="flash", brain_dir=tmp_path, client=fake_http)
    events = [e async for e in bridge.stream_execute(title="Test", prompt="Do work", poll_interval=0.01, timeout_sec=1.0)]
    done = [e for e in events if e["type"] == "bridge_done"][0]
    assert done["text"] == "Antigravity a executat comanda pe PC."
    assert done["antigravity_conversation_id"] == "ag_conv_123456"
    assert any(u.endswith("/CreateConversation") for u, _ in fake_http.calls)
    archive_calls = [body for u, body in fake_http.calls if u.endswith("/UpdateConversation")]
    assert len(archive_calls) == 1
    assert archive_calls[0]["annotations"]["archived"] is True


@pytest.mark.asyncio
async def test_orchestrator_routes_gemini_to_grok_into_antigravity(tmp_path: Path) -> None:
    fake_http = _FakeHTTPClient(tmp_path)
    bridge = AntigravityBridge("127.0.0.1:9999", "csrf-tok", model="flash", brain_dir=tmp_path, client=fake_http)
    gem_client = SimpleNamespace(aio=SimpleNamespace(models=_FakeGemModels()))
    router = AIRouter(providers={ProviderName.GEMINI: GeminiProvider("gk", model="test-gem", client=gem_client)})

    events = [
        e
        async for e in stream_orchestrated(
            router,
            prompt="fa o poza",
            mode=ExecutionMode.GEMINI_TO_GROK,
            domain_name="Media",
            domain_system_prompt="Expert foto",
            history=[],
            gemini_model="test-gem",
            antigravity_bridge=bridge,
            bridge_enabled=True,
        )
    ]
    opt = [e for e in events if e["type"] == "optimized_prompt"][0]
    done = [e for e in events if e["type"] == "done"][0]
    assert opt["text"] == "AG_PROMPT(fa o poza)"
    assert done["provider_label"] == "Gemini → Antigravity (PC)"
    assert done["full_text"] == "Antigravity a executat comanda pe PC."


@pytest.mark.asyncio
async def test_direct_gemini_routes_to_antigravity_and_slash_chat_stays_gemini(tmp_path: Path) -> None:
    fake_http = _FakeHTTPClient(tmp_path)
    bridge = AntigravityBridge("127.0.0.1:9999", "csrf-tok", model="flash", brain_dir=tmp_path, client=fake_http)
    gem_client = SimpleNamespace(aio=SimpleNamespace(models=_FakeGemModels()))
    router = AIRouter(providers={ProviderName.GEMINI: GeminiProvider("gk", model="test-gem", client=gem_client)})

    ag_events = [
        e
        async for e in stream_orchestrated(
            router,
            prompt="genereaza 2 poze cu lora in comfy",
            mode=ExecutionMode.DIRECT_GEMINI,
            domain_name="Media",
            domain_system_prompt="Expert ComfyUI",
            history=[
                AIMessage(role="user", content="foloseste LoRA portret"),
                AIMessage(role="assistant", content="Am notat LoRA portret."),
            ],
            gemini_model="test-gem",
            antigravity_bridge=bridge,
            bridge_enabled=True,
        )
    ]
    ag_done = [e for e in ag_events if e["type"] == "done"][0]
    assert ag_done["provider_label"] == "Gemini → Antigravity (PC)"
    assert ag_done["full_text"] == "Antigravity a executat comanda pe PC."
    sent_prompt = [b["prompt"][0]["text"] for u, b in fake_http.calls if u.endswith("/CreateConversation")][0]
    assert "foloseste LoRA portret" in sent_prompt
    assert "Istoric conversație continuă" in sent_prompt

    chat_events = [
        e
        async for e in stream_orchestrated(
            router,
            prompt="/chat salut",
            mode=ExecutionMode.DIRECT_GEMINI,
            domain_name="Media",
            domain_system_prompt="Expert ComfyUI",
            history=[],
            gemini_model="test-gem",
            antigravity_bridge=bridge,
            bridge_enabled=True,
        )
    ]
    chat_done = [e for e in chat_events if e["type"] == "done"][0]
    assert chat_done["provider_label"] == "Gemini"
    assert chat_done["full_text"] == "PLAIN_GEMINI_OK"
