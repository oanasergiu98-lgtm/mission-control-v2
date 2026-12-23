# STATE.md — mission-control-v2

- **Data:** 2026-12-23
- **Status:** **TOATE CELE 4 FAZE + BUILD `.ipa` CLOUD (VARIANTA A) FINALIZATE** (`insta-pc-agent` intact).
- **Livrabile complete:**
  - **Faza 1 & 2 (Core gRPC + AI Router):** `proto/mission_control.proto` (16 RPC-uri), stub-uri Python, server `grpc.aio` (`orchestrator/`), Bearer auth, SQLite WAL, Redis (+ fallback in-memory), `ai_router/` (`google-genai` + xAI Grok, **zero model ID-uri hardcodate**).
  - **Faza 3 (Module portate):** `modules/pc/` (RTX, RAM, disc, ComfyUI, LAN/Tailscale, screenshot JPEG chunked, control PC + guardrails), `modules/stt/transcriber.py`, `modules/media/comfy_worker.py`, `modules/social/` (IG Graph API, TikTok API, Fanvue OAuth 2.0 PKCE, Inbox, aprobări).
  - **Faza 4 (SwiftUI iOS 17+):** 15 fișiere Swift (`KeychainStore`, `AppModels`, `TransportProtocol`, `GRPCMapping`, `GRPCTransport`, `AudioRecorderManager`, `AppState` `@Observable`, `BiometricGateView` Face ID, 5 tab-uri) + fix `swift-protobuf` (`payloadJson`, `lanIp`, `tailscaleIp`) + `GRPCChannelPool` (`grpc-swift 1.24.2`).
  - **Varianta A (Build `.ipa` fără Mac):** `.github/workflows/build-ios.yml` (`macos-latest` cu selector `macos-latest`/`macos-26`/`macos-15`/`macos-15-intel`, cache plugin `protoc-gen-grpc-swift 1.24.2`, XcodeGen, `xcodebuild` unsigned `.ipa` + upload artifact), `ios-app/project.yml`, `ios-app/Info.plist`, `Assets.xcassets`, `proto/generate_swift.sh` și ghid Sideloadly/AltStore în [README_XCODE.md](file:///C:/Users/Sergiu98/.gemini/antigravity/scratch/mission-control-v2/ios-app/README_XCODE.md).
- **Verificat:**
  - `pytest -q` (inclusiv `plistlib` + checks CI + paritate 16 RPC-uri + zero modele hardcodate).
  - Toate fișierele `.py` și `.swift` scrise manual ≤ 250 linii.
- **Următorul pas (pentru utilizator):** Completează `.env`, urcă `mission-control-v2` pe un repo GitHub privat (`.env` e exclus de `.gitignore`), descarcă `.ipa`-ul din GitHub Actions și instalează-l pe iPhone cu Sideloadly/AltStore.
