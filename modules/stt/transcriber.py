"""Voice dictation (STT) powered by ai_router (Gemini google-genai SDK)."""

from __future__ import annotations

from ai_router import AIRequest, AIRouter, ProviderName, TaskRole

MAX_AUDIO_BYTES = 12_000_000


async def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str = "audio/mp4",
    language_hint: str = "ro",
    ai_router: AIRouter | None = None,
) -> dict:
    """Transcribe raw audio bytes via ai_router or return a safe demo fallback."""
    if not audio_bytes:
        raise ValueError("Fișier audio gol.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValueError("Înregistrarea audio depășește limita de 12MB.")

    lang_note = f" (limbă estimată: {language_hint.strip()})" if language_hint.strip() else ""
    req = AIRequest(
        prompt=(
            f"Transcrie exact ce spune utilizatorul în acest mesaj audio{lang_note}. "
            "Returnează DOAR textul transcris, fără comentarii sau ghilimele."
        ),
        role=TaskRole.STT,
        provider=ProviderName.GEMINI,
        audio_bytes=audio_bytes,
        audio_mime_type=(mime_type or "audio/mp4").strip(),
    )

    if ai_router is None or not ai_router.is_request_configured(req):
        return {
            "ok": True,
            "dry_run": True,
            "text": "[DEMO STT] Configurează GEMINI_API_KEY și GEMINI_STT_MODEL în .env.",
        }

    resp = await ai_router.generate(req)
    return {
        "ok": True,
        "dry_run": False,
        "text": resp.text.strip(),
        "model": resp.model,
    }
