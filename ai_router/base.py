"""Provider protocol implemented by all AI backends."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol
from ai_router.types import AIRequest, AIResponse, ProviderName


class AIProviderProtocol(Protocol):
    name: ProviderName

    def is_configured(self, role: str = "default", model_override: str = "") -> bool: ...

    async def generate(self, request: AIRequest) -> AIResponse: ...

    def stream(self, request: AIRequest) -> AsyncIterator[str]: ...
