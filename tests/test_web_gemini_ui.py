"""Tests for the Google Gemini-style Web UI API, 3-mode AI orchestrator, and SSE streaming."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from ai_router import AIRouter, ProviderName
from ai_router.gemini_provider import GeminiProvider
from ai_router.grok_provider import GrokProvider
from orchestrator.config import Settings
from web_api.app import create_web_app

AUTH = {"Authorization": "Bearer test-web-token"}


class _FakeGeminiModels:
    async def generate_content(self, model: str, contents, config=None):
        user_txt = contents[-1]["parts"][0]["text"]
        return SimpleNamespace(
            text=f"OPTIMIZED_FOR_GROK({user_txt})",
            usage_metadata=SimpleNamespace(prompt_token_count=5, candidates_token_count=6),
        )

    async def generate_content_stream(self, model: str, contents, config=None):
        async def _gen():
            yield SimpleNamespace(text="Gemini ")
            yield SimpleNamespace(text="stream ok")

        return _gen()


class _FakeGrokCompletions:
    def __init__(self) -> None:
        self.last_user_prompt = ""

    async def create(self, model: str, messages, stream: bool = False, **kwargs):
        self.last_user_prompt = messages[-1]["content"]
        if stream:
            async def _gen():
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Grok "))])
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=f"saw:{self.last_user_prompt}"))])

            return _gen()
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="grok-reply"))],
            usage=SimpleNamespace(prompt_tokens=4, completion_tokens=4),
        )


def _parse_sse(raw: str) -> list[dict]:
    events = []
    for block in raw.split("\n\n"):
        line = block.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    return events


def _build_client(tmp_path: Path, *, with_keys: bool = True) -> TestClient:
    env_file = tmp_path / ".env"
    env_file.write_text("GRPC_AUTH_TOKEN=test-web-token\n", encoding="utf-8")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        grpc_auth_token="test-web-token",
        sqlite_path=str(tmp_path / "web_test.db"),
        gemini_api_key="gk" if with_keys else "",
        gemini_model="test-gem-model" if with_keys else "",
        xai_api_key="xk" if with_keys else "",
        xai_model="test-grok-model" if with_keys else "",
    )
    if with_keys:
        gem_client = SimpleNamespace(aio=SimpleNamespace(models=_FakeGeminiModels()))
        grok_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeGrokCompletions()))
        router = AIRouter(
            providers={
                ProviderName.GEMINI: GeminiProvider("gk", model="test-gem-model", client=gem_client),
                ProviderName.GROK: GrokProvider("xk", model="test-grok-model", client=grok_client),
            }
        )
    else:
        router = AIRouter.from_settings(settings)
    app = create_web_app(settings=settings, ai_router=router, env_path=env_file)
    return TestClient(app)


def test_web_ui_auth_and_domains_and_settings(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/domains").status_code == 401
        assert client.get("/api/domains", headers={"Authorization": "Bearer wrong"}).status_code == 401

        doms = client.get("/api/domains", headers=AUTH)
        assert doms.status_code == 200
        ids = {d["domain_id"] for d in doms.json()["domains"]}
        assert ids == {"social", "media", "pc_dev"}

        upd = client.put("/api/domains/social", headers=AUTH, json={"system_prompt": "Prompt custom nou"})
        assert upd.status_code == 200
        assert upd.json()["domain"]["system_prompt"] == "Prompt custom nou"

        cfg = client.get("/api/settings", headers=AUTH).json()
        assert cfg["gemini_key_set"] is True and cfg["xai_key_set"] is True
        assert "gemini_api_key" not in cfg and "xai_api_key" not in cfg

        put_cfg = client.put("/api/settings", headers=AUTH, json={"gemini_model": "custom-g", "xai_model": "custom-x"})
        assert put_cfg.status_code == 200
        assert put_cfg.json()["gemini_model"] == "custom-g"
        assert put_cfg.json()["xai_model"] == "custom-x"


def test_conversations_crud_and_three_mode_sse_streaming(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        c = client.post("/api/conversations", headers=AUTH, json={"domain_id": "media"}).json()["conversation"]
        cid = c["conversation_id"]
        assert c["group"] == "Azi"

        r1 = client.post("/api/chat/stream", headers=AUTH, json={"conversation_id": cid, "domain_id": "media", "mode": "direct_gemini", "prompt": "hi"})
        e1 = _parse_sse(r1.text)
        assert any(e["type"] == "done" and e["provider_label"] == "Gemini" and e["full_text"] == "Gemini stream ok" for e in e1)

        r2 = client.post("/api/chat/stream", headers=AUTH, json={"conversation_id": cid, "domain_id": "media", "mode": "direct_grok", "prompt": "yo"})
        e2 = _parse_sse(r2.text)
        assert any(e["type"] == "done" and e["provider_label"] == "Grok" and "Grok saw:yo" in e["full_text"] for e in e2)

        r3 = client.post("/api/chat/stream", headers=AUTH, json={"conversation_id": cid, "domain_id": "media", "mode": "gemini_to_grok", "prompt": "portret neon"})
        e3 = _parse_sse(r3.text)
        opt = next(e for e in e3 if e["type"] == "optimized_prompt")
        done3 = next(e for e in e3 if e["type"] == "done")
        assert opt["text"] == "OPTIMIZED_FOR_GROK(portret neon)"
        assert done3["provider_label"] == "Gemini → Grok"
        assert "OPTIMIZED_FOR_GROK(portret neon)" in done3["full_text"]

        msgs = client.get(f"/api/conversations/{cid}/messages", headers=AUTH).json()["messages"]
        assert len(msgs) == 6
        assert msgs[-1]["optimized_prompt"] == "OPTIMIZED_FOR_GROK(portret neon)"

        ren = client.patch(f"/api/conversations/{cid}", headers=AUTH, json={"title": "Neon Test"})
        assert ren.json()["conversation"]["title"] == "Neon Test"
        assert client.delete(f"/api/conversations/{cid}", headers=AUTH).status_code == 200
        assert client.get(f"/api/conversations/{cid}/messages", headers=AUTH).json()["messages"] == []


def test_missing_api_keys_return_clean_sse_error_and_telemetry_ok(tmp_path: Path) -> None:
    with _build_client(tmp_path, with_keys=False) as client:
        r = client.post("/api/chat/stream", headers=AUTH, json={"domain_id": "social", "mode": "gemini_to_grok", "prompt": "test"})
        events = _parse_sse(r.text)
        assert any(e["type"] == "error" and "Configurație AI incompletă" in e["message"] for e in events)

        tel = client.get("/api/mission/telemetry", headers=AUTH)
        assert tel.status_code == 200
        assert "hostname" in tel.json()
