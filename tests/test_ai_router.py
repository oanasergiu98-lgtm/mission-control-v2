"""Tests for AI router, Gemini (google-genai) & Grok providers, and zero hardcoded model IDs."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import pytest
from ai_router import AIConfigError, AIRequest, AIRouter, ProviderName, TaskRole
from ai_router.gemini_provider import GeminiProvider
from ai_router.grok_provider import GrokProvider

ROOT = Path(__file__).resolve().parent.parent


class _FakeGeminiModels:
    def __init__(self) -> None:
        self.last_model = ""

    async def generate_content(self, model: str, contents, config=None):
        self.last_model = model
        return SimpleNamespace(
            text=f"gemini:{model}:{contents[-1]['parts'][0]['text']}",
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5),
        )

    async def generate_content_stream(self, model: str, contents, config=None):
        self.last_model = model

        async def _gen():
            yield SimpleNamespace(text="hello ")
            yield SimpleNamespace(text="gemini")

        return _gen()


class _FakeGrokCompletions:
    def __init__(self) -> None:
        self.last_model = ""

    async def create(self, model: str, messages, stream: bool = False, **kwargs):
        self.last_model = model
        if stream:
            async def _gen():
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="hello "))])
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="grok"))])

            return _gen()
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=f"grok:{model}:{messages[-1]['content']}"))],
            usage=SimpleNamespace(prompt_tokens=8, completion_tokens=4),
        )


def _make_router(gemini_model: str = "env-gemini-test", grok_model: str = "env-grok-test") -> tuple[AIRouter, _FakeGeminiModels, _FakeGrokCompletions]:
    gem_models = _FakeGeminiModels()
    grok_comp = _FakeGrokCompletions()
    gem_client = SimpleNamespace(aio=SimpleNamespace(models=gem_models))
    grok_client = SimpleNamespace(chat=SimpleNamespace(completions=grok_comp))
    router = AIRouter(
        providers={
            ProviderName.GEMINI: GeminiProvider(api_key="k", model=gemini_model, stt_model="env-stt-test", client=gem_client),
            ProviderName.GROK: GrokProvider(api_key="k", model=grok_model, client=grok_client),
        }
    )
    return router, gem_models, grok_comp


async def test_router_selects_by_role_and_override() -> None:
    router, gem_models, grok_comp = _make_router()
    arch_resp = await router.generate(AIRequest(prompt="design", role=TaskRole.ARCHITECTURE))
    assert arch_resp.provider == ProviderName.GEMINI
    assert arch_resp.model == "env-gemini-test"
    assert gem_models.last_model == "env-gemini-test"

    soc_resp = await router.generate(AIRequest(prompt="hook", role=TaskRole.SOCIAL))
    assert soc_resp.provider == ProviderName.GROK
    assert soc_resp.model == "env-grok-test"
    assert grok_comp.last_model == "env-grok-test"

    override_resp = await router.generate(
        AIRequest(prompt="hi", provider=ProviderName.GEMINI, model_override="custom-model-from-req")
    )
    assert override_resp.model == "custom-model-from-req"


async def test_router_streaming_both_providers() -> None:
    router, _, _ = _make_router()
    g_chunks = [c async for c in router.stream(AIRequest(prompt="x", provider=ProviderName.GEMINI))]
    x_chunks = [c async for c in router.stream(AIRequest(prompt="x", provider=ProviderName.GROK))]
    assert "".join(g_chunks) == "hello gemini"
    assert "".join(x_chunks) == "hello grok"


async def test_missing_env_model_raises_config_error() -> None:
    gem = GeminiProvider(api_key="", model="")
    grok = GrokProvider(api_key="", model="")
    with pytest.raises(AIConfigError):
        await gem.generate(AIRequest(prompt="test"))
    with pytest.raises(AIConfigError):
        await grok.generate(AIRequest(prompt="test"))


def test_no_hardcoded_legacy_model_ids_in_source() -> None:
    forbidden = ("gemini-3.8", "gemini-3.5", "gemini-2.5", "gemini-3.1", "gemini-3-flash", "gemini-4-", "grok-3")
    checked = 0
    for folder in (ROOT / "ai_router", ROOT / "orchestrator", ROOT / "modules"):
        for path in folder.rglob("*.py"):
            if "generated" in path.parts:
                continue
            checked += 1
            content = path.read_text(encoding="utf-8").lower()
            for token in forbidden:
                assert token not in content, f"Forbidden hardcoded model ID '{token}' found in {path}"
    assert checked >= 10
