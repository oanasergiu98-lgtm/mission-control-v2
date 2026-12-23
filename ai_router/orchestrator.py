"""3-mode AI Orchestrator with live Antigravity PC Bridge support."""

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
    GEMINI_TO_ANTIGRAVITY = "gemini_to_antigravity"
    GROK_TO_ANTIGRAVITY = "grok_to_antigravity"
    DIRECT_ANTIGRAVITY = "direct_antigravity"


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


def _build_antigravity_engineer_system(domain_name: str, domain_system_prompt: str) -> str:
    ctx = domain_system_prompt.strip() or "Asistent tehnic și creativ pe PC Windows."
    return (
        f"Ești un Prompt Engineer expert care scrie comenzi pentru **Antigravity** "
        f"(agent AI autonom care rulează direct pe PC-ul Windows al utilizatorului, poate genera imagini, "
        f"edita/crea proiecte, rula comenzi și controla fișiere).\n"
        f"Resurse reale pe PC:\n"
        f"- ComfyUI URL: http://127.0.0.1:8188\n"
        f"- ComfyUI folder: C:\\AI_Studio\\ComfyUI\n"
        f"- Workspace proiect: C:\\Users\\Sergiu98\\.gemini\\antigravity\\scratch\\mission-control-v2 "
        f"(modulul `modules/media/comfy.py` poate trimite workflow-uri cu LoRA în ComfyUI).\n"
        f"Domeniu activ: {domain_name}. Context: {ctx}\n\n"
        "Sarcina ta: transformă cererea scurtă venită de pe telefon într-un prompt complet, explicit și "
        "direct executabil de către Antigravity pe PC.\n"
        "Reguli stricte:\n"
        "- Returnează DOAR promptul final pentru Antigravity (fără introduceri sau ghilimele exterioare).\n"
        "- Specifică obiectivul clar, pașii concreți (inclusiv apelarea ComfyUI / `modules/media/comfy.py` când cere poze/LoRA), formatul de ieșire și verificarea finală.\n"
        "- Păstrează limba cererii utilizatorului (engleză doar pentru prompturi foto/video)."
    )


async def _run_direct(
    router: AIRouter,
    *,
    provider: ProviderName,
    label: str,
    stage: str,
    mode: ExecutionMode,
    prompt: str,
    model_override: str,
    system_prompt: str,
    history: list[AIMessage],
) -> AsyncIterator[dict[str, Any]]:
    yield {"type": "status", "stage": stage, "message": f"{label} generează răspunsul..."}
    req = AIRequest(
        prompt=prompt,
        provider=provider,
        model_override=model_override,
        system_prompt=system_prompt,
        history=history,
    )
    chunks: list[str] = []
    async for delta in router.stream(req):
        chunks.append(delta)
        yield {"type": "delta", "text": delta}
    yield {
        "type": "done",
        "mode": mode.value,
        "provider_label": label,
        "model": model_override,
        "optimized_prompt": "",
        "full_text": "".join(chunks).strip(),
    }


async def _dispatch_antigravity(
    bridge: Any,
    *,
    title: str,
    optimized_prompt: str,
    mode: ExecutionMode,
    provider_label: str,
    model_used: str,
) -> AsyncIterator[dict[str, Any]]:
    final_text = ""
    async for evt in bridge.stream_execute(title=title, prompt=optimized_prompt):
        if evt.get("type") == "bridge_done":
            final_text = str(evt.get("text") or "").strip()
        else:
            yield evt
    yield {
        "type": "done",
        "mode": mode.value,
        "provider_label": provider_label,
        "model": model_used,
        "optimized_prompt": optimized_prompt,
        "full_text": final_text,
    }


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
    antigravity_bridge: Any | None = None,
    bridge_enabled: bool = False,
) -> AsyncIterator[dict[str, Any]]:
    """Yield structured SSE events across AI chat and Antigravity PC bridge modes."""
    full_prompt = prompt.strip()
    if attachments_note.strip():
        full_prompt = f"{full_prompt}\n\n{attachments_note.strip()}"
    sys_prompt = domain_system_prompt.strip()
    use_bridge = bool(bridge_enabled and antigravity_bridge is not None and antigravity_bridge.configured)
    title = full_prompt[:60]

    try:
        if mode == ExecutionMode.DIRECT_ANTIGRAVITY or (
            mode == ExecutionMode.DIRECT_GEMINI and use_bridge and full_prompt.lower().startswith(("/ag ", "/pc "))
        ):
            clean = full_prompt[4:].strip() if full_prompt.lower().startswith(("/ag ", "/pc ")) else full_prompt
            if not use_bridge:
                yield {"type": "error", "message": "Antigravity Bridge nu este activ pe PC."}
                return
            async for evt in _dispatch_antigravity(
                antigravity_bridge, title=clean[:60], optimized_prompt=clean,
                mode=mode, provider_label="Antigravity (PC)", model_used=antigravity_bridge.model,
            ):
                yield evt
            return

        if mode == ExecutionMode.DIRECT_GEMINI and full_prompt.lower().startswith("/chat "):
            clean_chat = full_prompt[6:].strip()
            async for evt in _run_direct(
                router, provider=ProviderName.GEMINI, label="Gemini", stage="gemini",
                mode=mode, prompt=clean_chat, model_override=gemini_model.strip(),
                system_prompt=sys_prompt, history=history,
            ):
                yield evt
            return

        if mode == ExecutionMode.DIRECT_GEMINI and not use_bridge:
            async for evt in _run_direct(
                router, provider=ProviderName.GEMINI, label="Gemini", stage="gemini",
                mode=mode, prompt=full_prompt, model_override=gemini_model.strip(),
                system_prompt=sys_prompt, history=history,
            ):
                yield evt
            return

        if mode in (ExecutionMode.DIRECT_GROK, ExecutionMode.GROK_TO_ANTIGRAVITY) and use_bridge:
            if router.is_configured(ProviderName.GROK):
                yield {"type": "status", "stage": "grok_engineer", "message": "Grok optimizează promptul pentru Antigravity..."}
                g_resp = await router.generate(AIRequest(
                    prompt=full_prompt, provider=ProviderName.GROK, model_override=grok_model.strip(),
                    system_prompt=_build_antigravity_engineer_system(domain_name, sys_prompt), history=history[-6:],
                ))
                opt = g_resp.text.strip() or full_prompt
                yield {"type": "optimized_prompt", "text": opt, "model": g_resp.model}
                label, m_used = "Grok → Antigravity (PC)", f"{g_resp.model} → {antigravity_bridge.model}"
            else:
                opt, label, m_used = full_prompt, "Antigravity (PC)", antigravity_bridge.model
            async for evt in _dispatch_antigravity(
                antigravity_bridge, title=title, optimized_prompt=opt,
                mode=mode, provider_label=label, model_used=m_used,
            ):
                yield evt
            return

        if mode == ExecutionMode.DIRECT_GROK:
            async for evt in _run_direct(
                router, provider=ProviderName.GROK, label="Grok", stage="grok",
                mode=mode, prompt=full_prompt, model_override=grok_model.strip(),
                system_prompt=sys_prompt, history=history,
            ):
                yield evt
            return

        # GEMINI_TO_GROK (default on iPhone), DIRECT_GEMINI (when bridge active), and GEMINI_TO_ANTIGRAVITY
        if use_bridge:
            yield {"type": "status", "stage": "gemini_engineer", "message": "Gemini optimizează promptul pentru Antigravity..."}
            try:
                gem_resp = await router.generate(AIRequest(
                    prompt=full_prompt, provider=ProviderName.GEMINI, model_override=gemini_model.strip(),
                    system_prompt=_build_antigravity_engineer_system(domain_name, sys_prompt), history=history[-6:],
                ))
                opt = gem_resp.text.strip() or full_prompt
                yield {"type": "optimized_prompt", "text": opt, "model": gem_resp.model}
                label, m_used = "Gemini → Antigravity (PC)", f"{gem_resp.model} → {antigravity_bridge.model}"
            except Exception as gem_exc:
                yield {"type": "status", "stage": "antigravity", "message": f"Gemini indisponibil ({str(gem_exc)[:48]}) — trimit direct la Antigravity..."}
                opt = f"{full_prompt}\n\n[Context PC: ComfyUI http://127.0.0.1:8188, C:\\AI_Studio\\ComfyUI, workspace mission-control-v2]"
                label, m_used = "Antigravity (PC)", antigravity_bridge.model
            async for evt in _dispatch_antigravity(
                antigravity_bridge, title=title, optimized_prompt=opt, mode=mode,
                provider_label=label, model_used=m_used,
            ):
                yield evt
            return

        yield {"type": "status", "stage": "gemini_engineer", "message": "Gemini optimizează promptul pentru Grok..."}
        gem_resp = await router.generate(AIRequest(
            prompt=full_prompt, provider=ProviderName.GEMINI, model_override=gemini_model.strip(),
            system_prompt=_build_engineer_system(domain_name, sys_prompt), history=history[-6:],
        ))
        opt = gem_resp.text.strip() or full_prompt
        yield {"type": "optimized_prompt", "text": opt, "model": gem_resp.model}
        yield {"type": "status", "stage": "grok_execute", "message": "Grok generează răspunsul final..."}
        chunks: list[str] = []
        async for delta in router.stream(AIRequest(
            prompt=opt, provider=ProviderName.GROK, model_override=grok_model.strip(),
            system_prompt=sys_prompt, history=history,
        )):
            chunks.append(delta)
            yield {"type": "delta", "text": delta}
        yield {
            "type": "done", "mode": mode.value, "provider_label": "Gemini → Grok",
            "model": grok_model.strip() or gem_resp.model, "optimized_prompt": opt,
            "full_text": "".join(chunks).strip(),
        }
    except AIConfigError as exc:
        yield {"type": "error", "message": f"Configurație AI incompletă: {exc}"}
    except Exception as exc:
        yield {"type": "error", "message": f"Eroare API AI: {exc}"}
