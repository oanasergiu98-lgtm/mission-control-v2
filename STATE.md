# STATE.md — mission-control-v2

- **Data:** 2026-12-23
- **Status:** **Fazele 1–4 + CI Codemagic M2 (fix Xcode 27: `NIOCore` + `nonisolated`)** (`insta-pc-agent` intact).
- **Livrabile:**
  - **Backend (Faza 1–3):** `proto/mission_control.proto` (16 RPC-uri), `orchestrator/` (`grpc.aio`, Bearer auth, SQLite WAL, Redis + fallback in-memory), `ai_router/` (`google-genai` + xAI Grok, zero model ID-uri hardcodate), `modules/` (`pc`, `stt`, `media`, `social`).
  - **Client iOS (Faza 4):** 15 fișiere SwiftUI iOS 17+ (`@Observable`, `grpc-swift 1.24.2`, Keychain, Face ID, 5 tab-uri), `ios-app/project.yml`, `ios-app/Info.plist`, `Assets.xcassets`.
  - **Cloud `.ipa` fără Mac:**
    - `codemagic.yaml` (`mac_mini_m2`, cache `protoc-gen-grpc-swift 1.24.2`, XcodeGen, `xcodebuild` unsigned `.ipa` -> `build/MissionControl-v2-unsigned.ipa`).
    - `.github/workflows/build-ios.yml` + `.github/workflows/test-backend.yml` (`ubuntu-latest` verificat verde 29/29 în 44s; runner-ele macOS GitHub au rămas blocate la alocare pe contul nou).
- **Următorul pas:** Utilizatorul conectează `oanasergiu98-lgtm/mission-control-v2` în Codemagic (`codemagic.io`), pornește build-ul `ios-unsigned-ipa`, descarcă `.ipa`-ul și îl instalează cu Sideloadly.
