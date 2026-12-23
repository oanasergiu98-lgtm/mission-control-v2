# STATE.md — mission-control-v2

- **Data:** 2026-12-23
- **Status:** **COMPLET v2.1 (Backend gRPC/Web + Web UI Gemini-style + iOS SwiftUI)** (`insta-pc-agent` intact).
- **Îmbunătățiri implementate:**
  - **Corecții & Moduri AI (`ai_router/orchestrator.py`, `prompts.py`, `routes_chat.py`):** referință corectată spre `modules/media/comfy_worker.py`; selector pe 2 niveluri **💬 Chat** (`Gemini`, `Grok`, `Gemini → Grok` cu `bypass_bridge`) vs **🖥️ PC** (`Gemini → AG`, `Grok → AG`, `Direct AG`).
  - **Setări Antigravity Bridge & ComfyUI (`routes_domains.py`, `settings.js`, `GeminiSettingsSheet.swift`):** toggle `antigravity_bridge_enabled`, `antigravity_model`, `comfyui_url` + indicator `PC Bridge ON/OFF`.
  - **ComfyUI Studio + Galerie (`routes_comfy.py`, `mission_comfy.js`, `ComfyStudioView.swift`):** status live, preseturi (`Kiala Chroma`, `RealVisXL`, `Lustify`), aspect ratio, ReActor, galerie output + lightbox & „Trimite în Chat”.
  - **Voice STT & Atașamente (`routes_chat.py`, `voice.js`, `GeminiInputBar.swift`):** microfon `MediaRecorder` → `/api/stt` pe Web; `PhotosPicker` + preview thumbnail pe iPhone & Web.
  - **CRUD Domenii + Căutare + Export (`db_chat.py`, `domain_modal.js`, `DomainEditorSheet.swift`, `sidebar.js`):** creare/editare/ștergere Gem-uri, căutare conversații, export `.md`.
  - **Panou Mission Control (`mission.js`, `mission_social.js`, `routes_mission.py`):** 4 tab-uri curate (`RTX & PC` cu auto-refresh 4s + alerte termice/VRAM + Lock PC, `ComfyUI Studio`, `Social & Aprobări` cu editor JSON + Postări + Inbox Reply All/editabil, `Servicii` diagnostic).
- **Verificat:**
  - `pytest -q`: **39/39 trecute** (cu `tests/test_web_upgrades.py`), `FILES_OVER_250=0`.
- **Următorul pas:** Memorie permanentă pentru 10.000+ mesaje activă (`modules/chat_memory.py`, SQLite `conversation_memory` + backup append-only `data/chat_archive/<id>.jsonl`, `list_recent_messages` DESC, fallback determinist `429`) + `:8080` repornit cu `LS=True CSRF=True`. Modificările v2.1 din cealaltă sesiune sunt păstrate live.
