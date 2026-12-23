"""xAI Grok provider using the official OpenAI-compatible async client."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from ai_router.types import (
    AIConfigError,
    AIRequest,
    AIResponse,
    ProviderName,
)


class GrokProvider:
    """Async xAI Grok client with zero hardcoded model IDs."""

    name = ProviderName.GROK

    def __init__(
        self,
        api_key: str,
        model: str = "",
        base_url: str = "https://api.x.ai/v1",
        client: Any | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._model = (model or "").strip()
        self._base_url = (base_url or "https://api.x.ai/v1").strip()
        self._client = client

    def resolve_model(self, request: AIRequest) -> str:
        return request.model_override.strip() or self._model

    def is_configured(self, role: str = "default", model_override: str = "") -> bool:
        del role
        has_client = self._client is not None or bool(self._api_key)
        return has_client and bool(model_override.strip() or self._model)

    def _require_ready(self, request: AIRequest) -> tuple[Any, str]:
        model = self.resolve_model(request)
        if not model:
            raise AIConfigError("xAI Grok model ID missing. Set XAI_MODEL in .env.")
        if self._client is None:
            if not self._api_key:
                raise AIConfigError("XAI_API_KEY missing. Set XAI_API_KEY in .env.")
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(api_key=self._api_key, base_url=self._base_url)
        return self._client, model

    def _build_messages(self, request: AIRequest) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if request.system_prompt.strip():
            messages.append({"role": "system", "content": request.system_prompt.strip()})
        for msg in request.history:
            if msg.content.strip():
                messages.append({"role": msg.role, "content": msg.content})
        if request.prompt.strip():
            messages.append({"role": "user", "content": request.prompt})
        return messages

    async def generate(self, request: AIRequest) -> AIResponse:
        client, model = self._require_ready(request)
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(request),
            "stream": False,
        }
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        completion = await client.chat.completions.create(**kwargs)
        choices = getattr(completion, "choices", None) or []
        content = ""
        if choices:
            message = getattr(choices[0], "message", None)
            content = getattr(message, "content", None) or ""
        usage = getattr(completion, "usage", None)
        return AIResponse(
            text=str(content).strip(),
            provider=self.name,
            model=model,
            prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[str]:
        client, model = self._require_ready(request)
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(request),
            "stream": True,
        }
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        stream_iter = await client.chat.completions.create(**kwargs)
        async for chunk in stream_iter:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            text = getattr(delta, "content", None)
            if text:
                yield str(text)
