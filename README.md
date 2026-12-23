# Mission Control v2

Modular async **gRPC + Protocol Buffers** multi-agent orchestrator with **Redis** queue/pubsub, **SQLite** state, Bearer token auth, and a clean **`ai_router`** supporting **Google Gemini** (`google-genai`) and **xAI Grok** (OpenAI-compatible API) with **zero hardcoded model IDs**.

> The legacy project `insta-pc-agent` is kept strictly untouched as read-only reference.

## Project Layout

- `proto/` — `mission_control.proto` (`proto3`, `swift_prefix = "MC"`) + `generate.ps1`
- `orchestrator/` — async gRPC server, auth interceptor, SQLite, Redis queue/pubsub, EventBus, worker, `test_client.py`
- `ai_router/` — `GeminiProvider` (`google-genai`), `GrokProvider` (async OpenAI client), role-based `AIRouter`
- `web_api/` & `web_ui/` — Google Gemini-style Web UI (Tailwind CSS, Dark/Light mode, **Domeniile mele**, SSE streaming, **3 moduri AI: Direct Gemini, Direct Grok, Gemini → Grok**, panou RTX/ComfyUI/Aprobări)
- `modules/` — Phase 3 functional modules (`pc`, `stt`, `media`, `social`)
- `ios-app/` — Native **SwiftUI (iOS 17+)** app (`@Observable`, `grpc-swift`, Keychain, Face ID) — see [ios-app/README_XCODE.md](ios-app/README_XCODE.md)
- `tests/` — automated `pytest` suite (`fakeredis` + temp SQLite + in-process gRPC)

## Quick Start (Windows PowerShell)

### 1. Configure `.env`
Copy `.env.example` to `.env` and fill in your secrets and desired model IDs:
```powershell
Copy-Item .env.example .env
```
Important variables:
- `GRPC_AUTH_TOKEN` — strong shared secret sent as `authorization: Bearer <token>`
- `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_STT_MODEL` — from Google AI Studio
- `XAI_API_KEY`, `XAI_MODEL`, `XAI_BASE_URL` — from xAI console
- `REDIS_FALLBACK_MEMORY=true` — lets you run locally even before starting Redis

### 2. Optional: Start Redis
```powershell
docker compose up -d redis
```

### 3. Regenerate Python gRPC Stubs
```powershell
powershell -ExecutionPolicy Bypass -File .\proto\generate.ps1
```

### 4. Start the gRPC Server (with embedded worker)
```powershell
.\.venv\Scripts\python.exe -m orchestrator.server
```
To run the worker as a separate process, set `EMBED_WORKER=false` in `.env` and run:
```powershell
.\.venv\Scripts\python.exe -m orchestrator.worker
```

### 5. Run the Local CLI Smoke Test
```powershell
.\.venv\Scripts\python.exe -m orchestrator.test_client
```

### 6. Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Roadmap
- **Phase 1 & 2 (Done):** Monorepo, `mission_control.proto`, async gRPC core, Redis, SQLite, auth, `ai_router`, tests.
- **Phase 3 (Done):** PC telemetry (RTX/RAM/disk/ComfyUI/Tailscale), JPEG screenshot streaming, safe PC actions + guardrails, STT via Gemini SDK, ComfyUI workflow builders, Instagram/TikTok/Fanvue official APIs (with safe dry-run), unified Inbox & post-approval execution.
- **Phase 4 (Done):** Native SwiftUI iOS 17+ app (`@Observable`, `grpc-swift` 1.24.2, Keychain, Face ID, Dashboard, RTX Telemetry, Command + STT, Approvals/Social/Inbox, Settings) + **Windows-friendly cloud `.ipa` build** via GitHub Actions (`.github/workflows/build-ios.yml` + `ios-app/project.yml`) — see [ios-app/README_XCODE.md](ios-app/README_XCODE.md).

## Phase 3 Environment Variables (Optional)
All Phase 3 integrations run in safe dry-run mode until configured in `.env`:
- **PC & Media:** `COMFYUI_URL`, `COMFYUI_DIR`, `ALLOWED_ROOTS`, `AUTO_APPROVE_COMMANDS`
- **Instagram:** `PUBLIC_BASE_URL` (HTTPS), `IG_USER_ID`, `IG_ACCESS_TOKEN`, `IG_GRAPH_VERSION`
- **TikTok:** `TIKTOK_ACCESS_TOKEN`
- **Fanvue:** `FANVUE_CLIENT_ID`, `FANVUE_CLIENT_SECRET`, `FANVUE_ACCESS_TOKEN`, `FANVUE_REFRESH_TOKEN`, `FANVUE_API_VERSION`
- **Inbox Persona:** `REPLY_PERSONA`
