"""3-mode AI Orchestrator: Direct Gemini, Direct Grok, and Gemini -> Grok prompt engineering."""

from __future__ import annotations

from collections.abc import AsyncIterator
from enum import Enum
from typing import Any
from ai_router.router import AIRouter
from ai_router.types import AIConfigError, AIMessage, AIRequest, ProviderName


class ExecutionMode(str, Enum):
    DIRECT_GEMINI = "direct_gemini"
    DIRECT_GROK = "direct_grok"
    GEMINI_TO_GROK = "gemini_to_grok"


def _build_engineer_system(domain_name: str, domain_system_prompt: str) -> str:
    ctx = domain_system_prompt.strip() or "Asistent AI versatil."
    return (
        f"Ești un Prompt Engineer expert specializat în domeniul: {domain_name}.\n"
        f"Contextul domeniului: {ctx}\n\n"
        "Sarcina ta: transformă cererea brută a utilizatorului într-un prompt extrem de clar, "
        "structurat, detaliat și optimizat pentru xAI Grok.\n"
        "Reguli stricte:\n"
        "- Returnează DOAR promptul optimizat (fără introduceri, fără 'Iată promptul:', fără ghilimele exterioare).\n"
        "- Păstrează limba cererii utilizatorului (sau engleză doar dacă cere prompturi vizuale/ComfyUI).\n"
        "- Include constrângeri de calitate, structură așteptată și ton adecvat domeniului."
    )


async def stream_orchestrated(
    router: AIRouter,
    *,
    prompt: str,
    mode: ExecutionMode,
    domain_name: str,
    domain_system_prompt: str,
    history: list[AIMessage],
    gemini_model: str = "",
    grok_model: str = "",
    attachments_note: str = "",
) -> AsyncIterator[dict[str, Any]]:
    """Yield structured SSE events across the 3 execution modes."""
    full_prompt = prompt.strip()
    if attachments_note.strip():
        full_prompt = f"{full_prompt}\n\n{attachments_note.strip()}"

    sys_prompt = domain_system_prompt.strip()

    try:
        if mode == ExecutionMode.DIRECT_GEMINI:
            yield {"type": "status", "stage": "gemini", "message": "Gemini generează răspunsul..."}
            req = AIRequest(
                prompt=full_prompt,
                provider=ProviderName.GEMINI,
                model_override=gemini_model.strip(),
                system_prompt=sys_prompt,
                history=history,
            )
            chunks: list[str] = []
            async for delta in router.stream(req):
                chunks.append(delta)
                yield {"type": "delta", "text": delta}
            yield {
                "type": "done",
                "mode": mode.value,
                "provider_label": "Gemini",
                "model": gemini_model.strip(),
                "optimized_prompt": "",
                "full_text": "".join(chunks).strip(),
            }
            return

        if mode == ExecutionMode.DIRECT_GROK:
            yield {"type": "status", "stage": "grok", "message": "Grok generează răspunsul..."}
            req = AIRequest(
                prompt=full_prompt,
                provider=ProviderName.GROK,
                model_override=grok_model.strip(),
                system_prompt=sys_prompt,
                history=history,
            )
            chunks = []
            async for delta in router.stream(req):
                chunks.append(delta)
                yield {"type": "delta", "text": delta}
            yield {
                "type": "done",
                "mode": mode.value,
                "provider_label": "Grok",
                "model": grok_model.strip(),
                "optimized_prompt": "",
                "full_text": "".join(chunks).strip(),
            }
            return

        # GEMINI -> GROK (Orchestrator mode)
        yield {
            "type": "status",
            "stage": "gemini_engineer",
            "message": "Gemini optimizează promptul pentru Grok...",
        }
        eng_req = AIRequest(
            prompt=full_prompt,
            provider=ProviderName.GEMINI,
            model_override=gemini_model.strip(),
            system_prompt=_build_engineer_system(domain_name, sys_prompt),
            history=history[-6:],
        )
        gem_resp = await router.generate(eng_req)
        optimized_prompt = gem_resp.text.strip() or full_prompt
        yield {
            "type": "optimized_prompt",
            "text": optimized_prompt,
            "model": gem_resp.model,
        }

        yield {
            "type": "status",
            "stage": "grok_execute",
            "message": "Grok generează răspunsul final...",
        }
        grok_req = AIRequest(
            prompt=optimized_prompt,
            provider=ProviderName.GROK,
            model_override=grok_model.strip(),
            system_prompt=sys_prompt,
            history=history,
        )
        chunks = []
        async for delta in router.stream(grok_req):
            chunks.append(delta)
            yield {"type": "delta", "text": delta}
        yield {
            "type": "done",
            "mode": mode.value,
            "provider_label": "Gemini → Grok",
            "model": grok_model.strip() or gem_resp.model,
            "optimized_prompt": optimized_prompt,
            "full_text": "".join(chunks).strip(),
        }
    except AIConfigError as exc:
        yield {"type": "error", "message": f"Configurație AI incompletă: {exc}"}
    except Exception as exc:
        yield {"type": "error", "message": f"Eroare API AI: {exc}"}
