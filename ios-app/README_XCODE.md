# Mission Control v2 — Ghid iPhone Nativ (SwiftUI + gRPC-Swift)

Aplicație nativă **SwiftUI (iOS 17+)** cu `@Observable`, `async/await`, `grpc-swift` (`1.24.2`), stocare token în **iOS Keychain** și protecție **Face ID**.

---

## 1. Windows (fără Mac) — Build gratuit `.ipa` pe GitHub Actions + Sideloadly / AltStore

Nu ai nevoie de macOS: fișierul [.github/workflows/build-ios.yml](../.github/workflows/build-ios.yml) compilează aplicația automat pe un **Mac virtual gratuit** de la GitHub Actions folosind **XcodeGen** ([project.yml](project.yml)).

### Pasul 1: Urcă proiectul pe GitHub (repository privat recomandat)
1. Creează un repo nou (privat) pe [github.com](https://github.com/new), ex: `mission-control-v2`.
2. Pe Windows, din folderul `mission-control-v2` (asigură-te că `.env` e ignorat de `.gitignore` — **nu urca niciodată chei API pe GitHub**):
   ```powershell
   git init
   git branch -M main
   git add .
   git commit -m "Mission Control v2 initial"
   git remote add origin https://github.com/<USERNAME>/mission-control-v2.git
   git push -u origin main
   ```

### Pasul 2: Descarcă `.ipa`-ul compilat
1. Pe GitHub, intră în tab-ul **Actions**.
2. Workflow-ul **Build iOS Mission Control (.ipa)** pornește automat la push (sau apasă **Run workflow** manual).
3. După ~5–10 minute (când apare bifă verde), deschide rularea și descarcă artefactul **`MissionControl-v2-unsigned-ipa`**.
4. Dezarhivează `.zip`-ul pentru a obține **`MissionControl-v2-unsigned.ipa`**.

### Pasul 3: Instalează `.ipa` pe iPhone din Windows (gratuit)
- **Cu Sideloadly (simplu):**
  1. Instalează **Sideloadly** + **iTunes/iCloud** (varianta desktop Apple, nu Microsoft Store) pe Windows.
  2. Conectează iPhone-ul prin cablu USB, trage `MissionControl-v2-unsigned.ipa` în Sideloadly, introdu Apple ID-ul gratuit și apasă **Start**.
  3. Pe iPhone: **Settings → General → VPN & Device Management** → apasă **Trust** pe profilul Apple ID.
- **Cu AltStore (reînnoire automată prin Wi-Fi):**
  - Instalează AltServer pe Windows și AltStore pe iPhone, apoi deschide `MissionControl-v2-unsigned.ipa` în AltStore → **My Apps → `+`**.

*(Cu Apple ID gratuit, aplicația expiră la 7 zile și se reînnoiește automat prin Wi-Fi cu AltStore sau într-un click prin Sideloadly.)*

---

## 2. Conectare la PC prin Tailscale
1. Instalează **Tailscale** pe PC Windows și pe iPhone (același cont).
2. Pe PC Windows, în `.env`, setează `GRPC_HOST=0.0.0.0` (sau IP-ul Tailscale `100.x.x.x`) și `GRPC_PORT=50051`.
3. Pornește serverul:
   ```powershell
   .\.venv\Scripts\python.exe -m orchestrator.server
   ```
4. Pe iPhone, deschide **Mission Control**, treci de **Face ID**, intră în **Settings**, introdu IP-ul Tailscale al PC-ului, portul `50051` și tokenul `GRPC_AUTH_TOKEN` din `.env` (salvat criptat în **iOS Keychain**), apoi apasă **Salvează & Testează conexiunea (Ping)**.

---

## 3. Alternativă: Build local pe Mac cu Xcode (dacă ai acces la macOS)
```bash
brew install protobuf swift-protobuf xcodegen
# Construiește plugin-ul protoc-gen-grpc-swift 1.24.2 și rulează:
chmod +x proto/generate_swift.sh
GRPC_SWIFT_PLUGIN=/path/to/protoc-gen-grpc-swift ./proto/generate_swift.sh
xcodegen generate --spec ios-app/project.yml --project ios-app
open ios-app/MissionControlApp.xcodeproj
```

## 4. Ecrane incluse
- **Dashboard:** status live gRPC, sănătate Redis/SQLite, modele active citite din `.env`, acțiuni rapide și feed evenimente.
- **RTX & PC:** telemetrie live GPU RTX (utilizare %, VRAM, temperatură), RAM, disc, status/control ComfyUI, screenshot live și taste rapide.
- **Command & STT:** alegere rută (`Auto`, `Architecture`, `Social`, `Media GPU`, `PC Control`, `Inbox`, `Council`), provider (`Auto`, `Gemini`, `Grok`), dictare vocală iPhone (AAC `.m4a` → `TranscribeAudio`) și consolă log-uri live.
- **Approvals & Social:** coadă aprobări (`Aprobă` / `Editează JSON` / `Respinge`), listă postări și Inbox unificat (`Sync Inbox` / `Reply All`).
- **Settings:** configurare IP/port/TLS, Keychain token și toggle Face ID.
