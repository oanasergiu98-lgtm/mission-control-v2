"""Google Gemini provider powered by the official `google-genai` SDK."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from ai_router.types import (
    AIConfigError,
    AIRequest,
    AIResponse,
    ProviderName,
    TaskRole,
)


class GeminiProvider:
    """Async Gemini client with zero hardcoded model IDs."""

    name = ProviderName.GEMINI

    def __init__(
        self,
        api_key: str,
        model: str = "",
        stt_model: str = "",
        client: Any | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._model = (model or "").strip()
        self._stt_model = (stt_model or "").strip()
        self._client = client

    def resolve_model(self, request: AIRequest) -> str:
        override = request.model_override.strip()
        if override:
            return override
        if request.role == TaskRole.STT and self._stt_model:
            return self._stt_model
        return self._model

    def is_configured(self, role: str = "default", model_override: str = "") -> bool:
        has_client = self._client is not None or bool(self._api_key)
        model = model_override.strip() or (
            self._stt_model if role == TaskRole.STT.value and self._stt_model else self._model
        )
        return has_client and bool(model)

    def _require_ready(self, request: AIRequest) -> tuple[Any, str]:
        model = self.resolve_model(request)
        if not model:
            env_hint = "GEMINI_STT_MODEL or GEMINI_MODEL" if request.role == TaskRole.STT else "GEMINI_MODEL"
            raise AIConfigError(f"Gemini model ID missing. Set {env_hint} in .env.")
        if self._client is None:
            if not self._api_key:
                raise AIConfigError("GEMINI_API_KEY missing. Set GEMINI_API_KEY in .env.")
            from google import genai

            self._client = genai.Client(api_key=self._api_key)
        return self._client, model

    def _build_contents(self, request: AIRequest) -> list[Any]:
        contents: list[Any] = []
        for msg in request.history:
            if msg.content.strip():
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})

        parts: list[Any] = []
        if request.prompt.strip():
            parts.append({"text": request.prompt})
        if request.audio_bytes:
            from google.genai import types as genai_types

            mime = request.audio_mime_type.strip() or "audio/mp4"
            parts.append(genai_types.Part.from_bytes(data=request.audio_bytes, mime_type=mime))
        if parts:
            contents.append({"role": "user", "parts": parts})
        return contents

    def _build_config(self, request: AIRequest) -> dict[str, Any] | None:
        cfg: dict[str, Any] = {}
        if request.system_prompt.strip():
            cfg["system_instruction"] = request.system_prompt.strip()
        if request.temperature is not None:
            cfg["temperature"] = request.temperature
        return cfg or None

    async def generate(self, request: AIRequest) -> AIResponse:
        client, model = self._require_ready(request)
        contents = self._build_contents(request)
        config = self._build_config(request)
        response = await client.aio.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )
        text = getattr(response, "text", None) or ""
        usage = getattr(response, "usage_metadata", None)
        return AIResponse(
            text=str(text).strip(),
            provider=self.name,
            model=model,
            prompt_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0),
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[str]:
        client, model = self._require_ready(request)
        contents = self._build_contents(request)
        config = self._build_config(request)
        stream_iter = await client.aio.models.generate_content_stream(
            model=model,
            contents=contents,
            config=config,
        )
        async for chunk in stream_iter:
            delta = getattr(chunk, "text", None)
            if delta:
                yield str(delta)
