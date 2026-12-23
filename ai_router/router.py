"""Role-based AI router delegating to Google Gemini and xAI Grok."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING
from ai_router.base import AIProviderProtocol
from ai_router.gemini_provider import GeminiProvider
from ai_router.grok_provider import GrokProvider
from ai_router.types import (
    AIConfigError,
    AIRequest,
    AIResponse,
    ProviderName,
    TaskRole,
)

if TYPE_CHECKING:
    from orchestrator.config import Settings


class AIRouter:
    """Selects provider and model from .env configuration without hardcoded IDs."""

    def __init__(
        self,
        providers: dict[ProviderName, AIProviderProtocol],
        role_routes: dict[TaskRole, ProviderName] | None = None,
        default_provider: ProviderName = ProviderName.GEMINI,
    ) -> None:
        self._providers = providers
        self._default_provider = default_provider
        self._role_routes = role_routes or {
            TaskRole.ARCHITECTURE: ProviderName.GEMINI,
            TaskRole.SOCIAL: ProviderName.GROK,
            TaskRole.INBOX: ProviderName.GROK,
            TaskRole.STT: ProviderName.GEMINI,
            TaskRole.DEFAULT: default_provider,
        }

    @classmethod
    def from_settings(cls, settings: Settings) -> AIRouter:
        providers: dict[ProviderName, AIProviderProtocol] = {
            ProviderName.GEMINI: GeminiProvider(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                stt_model=settings.gemini_stt_model,
            ),
            ProviderName.GROK: GrokProvider(
                api_key=settings.xai_api_key,
                model=settings.xai_model,
                base_url=settings.xai_base_url,
            ),
        }
        default_p = _parse_provider(settings.ai_route_default_provider, ProviderName.GEMINI)
        arch_p = _parse_provider(settings.ai_route_architecture_provider, ProviderName.GEMINI)
        social_p = _parse_provider(settings.ai_route_social_provider, ProviderName.GROK)
        return cls(
            providers=providers,
            role_routes={
                TaskRole.ARCHITECTURE: arch_p,
                TaskRole.SOCIAL: social_p,
                TaskRole.INBOX: social_p,
                TaskRole.STT: ProviderName.GEMINI,
                TaskRole.DEFAULT: default_p,
            },
            default_provider=default_p,
        )

    def resolve_provider(self, request: AIRequest) -> AIProviderProtocol:
        name = request.provider
        if name == ProviderName.AUTO:
            name = self._role_routes.get(request.role, self._default_provider)
        provider = self._providers.get(name)
        if provider is None:
            raise AIConfigError(f"Unknown AI provider: {name.value}")
        return provider

    def is_request_configured(self, request: AIRequest) -> bool:
        try:
            provider = self.resolve_provider(request)
        except AIConfigError:
            return False
        return provider.is_configured(
            role=request.role.value,
            model_override=request.model_override,
        )

    async def generate(self, request: AIRequest) -> AIResponse:
        provider = self.resolve_provider(request)
        return await provider.generate(request)

    async def stream(self, request: AIRequest) -> AsyncIterator[str]:
        provider = self.resolve_provider(request)
        async for chunk in provider.stream(request):
            yield chunk


def _parse_provider(raw: str, fallback: ProviderName) -> ProviderName:
    cleaned = (raw or "").strip().lower()
    if cleaned == ProviderName.GEMINI.value:
        return ProviderName.GEMINI
    if cleaned == ProviderName.GROK.value:
        return ProviderName.GROK
    return fallback
