# STATE.md — mission-control-v2

- **Data:** 2026-12-23
- **Status:** **COMPLET & LIVE** — Build iOS `.ipa` verde (`5.92 MB`), server gRPC pornit și verificat pe Tailscale (`100.119.182.46:50051`), `insta-pc-agent` intact.
- **Livrabile:**
  - **Backend (Faza 1–3):** `proto/mission_control.proto` (16 RPC-uri), `orchestrator/` (`grpc.aio` pe `0.0.0.0:50051`, Bearer auth, SQLite WAL, Redis + fallback in-memory, `start_mission_control.bat`), `ai_router/` (`google-genai` + xAI Grok, zero model ID-uri hardcodate), `modules/` (`pc`, `stt`, `media`, `social`).
  - **Client iOS (Faza 4):** 15 fișiere SwiftUI iOS 17+ (`@Observable`, `grpc-swift 1.24.2`, Keychain, Face ID, 5 tab-uri), `ios-app/project.yml`, `ios-app/Info.plist`, `Assets.xcassets`.
  - **Build `.ipa` verificat:** Codemagic Build #2 (`f66d2a1`, Xcode 27.2, `mac_mini_m2`) — **11/11 pași verzi (`6m 47s`)**, artefact **`MissionControl-v2-unsigned.ipa` (`5.92 MB`)**.
- **Verificat:**
  - `pytest -q`: **29/29 trecute**, zero avertismente.
  - Smoke test live: **`SMOKE_TEST_PASSED`** atât pe `127.0.0.1:50051`, cât și pe Tailscale **`100.119.182.46:50051`** (`RTX 2070 SUPER`, `comfy=True`, `sqlite=True`).
  - `.env` și `*.ipa` sunt excluse de `.gitignore` (zero secrete în Git).
- **Următorul pas:** Utilizatorul descarcă `MissionControl-v2-unsigned.ipa` din Codemagic în browser, îl instalează pe iPhone prin Sideloadly, adaugă cheile AI în `.env` (opțional) și se conectează la `100.119.182.46:50051` cu `GRPC_AUTH_TOKEN` din `.env`.
