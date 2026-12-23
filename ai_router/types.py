"""Shared Pydantic models and enums for the AI router."""

from __future__ import annotations

from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


class AIConfigError(RuntimeError):
    """Raised when a requested AI provider or model ID is missing from .env."""


class ProviderName(str, Enum):
    AUTO = "auto"
    GEMINI = "gemini"
    GROK = "grok"


class TaskRole(str, Enum):
    DEFAULT = "default"
    ARCHITECTURE = "architecture"
    SOCIAL = "social"
    INBOX = "inbox"
    STT = "stt"


class AIMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class AIRequest(BaseModel):
    prompt: str = ""
    role: TaskRole = TaskRole.DEFAULT
    provider: ProviderName = ProviderName.AUTO
    model_override: str = ""
    system_prompt: str = ""
    history: list[AIMessage] = Field(default_factory=list)
    temperature: float | None = None
    audio_bytes: bytes | None = None
    audio_mime_type: str = ""


class AIResponse(BaseModel):
    text: str
    provider: ProviderName
    model: str
    prompt_tokens: int = 0
    output_tokens: int = 0
