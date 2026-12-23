import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

struct TelemetryRTXView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        NavigationStack {
            List {
                if let t = state.telemetry {
                    Section("GPU RTX") {
                        LabeledContent("Placă", value: t.gpu.available ? t.gpu.name : "Nedetectată")
                        if t.gpu.available {
                            ProgressView(value: Double(t.gpu.utilizationPct), total: 100) {
                                Text("Utilizare: \(t.gpu.utilizationPct)%")
                            }
                            let vramRatio = t.gpu.vramTotalMB > 0 ? Double(t.gpu.vramUsedMB) / Double(t.gpu.vramTotalMB) : 0
                            ProgressView(value: min(1.0, vramRatio)) {
                                Text("VRAM: \(t.gpu.vramUsedMB) / \(t.gpu.vramTotalMB) MB")
                            }
                            LabeledContent("Temperatură", value: "\(t.gpu.temperatureC) °C")
                        }
                    }

                    Section("Sistem & Rețea") {
                        ProgressView(value: Double(t.ramPercent), total: 100) {
                            Text(String(format: "RAM: %.1f / %.1f GB (%d%%)", t.ramUsedGB, t.ramTotalGB, t.ramPercent))
                        }
                        LabeledContent("Disc liber", value: String(format: "%.1f / %.1f GB", t.diskFreeGB, t.diskTotalGB))
                        LabeledContent("Coadă Redis", value: "\(t.redisQueueDepth)")
                        LabeledContent("LAN IP", value: t.lanIP)
                        if !t.tailscaleIP.isEmpty {
                            LabeledContent("Tailscale IP", value: t.tailscaleIP)
                        }
                    }

                    Section("ComfyUI Local") {
                        LabeledContent("Status", value: t.comfyUI.online ? "Online" : "Offline")
                        LabeledContent("Job-uri", value: "Rulează: \(t.comfyUI.runningCount) • Coadă: \(t.comfyUI.pendingCount)")
                        HStack {
                            Button("Start") { Task { await state.sendPCAction(.comfyStart) } }
                            Spacer()
                            Button("Interrupt") { Task { await state.sendPCAction(.comfyInterrupt) } }
                            Spacer()
                            Button("Free VRAM") { Task { await state.sendPCAction(.comfyFreeVRAM) } }
                        }
                        .buttonStyle(.bordered)
                        .controlSize(.small)
                    }
                } else {
                    Section {
                        Text("Se așteaptă telemetria live de la PC...").foregroundStyle(.secondary)
                    }
                }

                Section("Captură ecran live") {
                    screenshotPreview
                    Button {
                        Task { await state.captureScreenshot() }
                    } label: {
                        Label("Actualizează Screenshot", systemImage: "arrow.clockwise")
                    }
                }

                Section("Taste rapide PC") {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            keyBtn("Alt+Tab", key: "alt_tab")
                            keyBtn("Win+D", key: "win_d")
                            keyBtn("Play", key: "media_play")
                            keyBtn("Vol -", key: "vol_down")
                            keyBtn("Vol +", key: "vol_up")
                            keyBtn("Mute", key: "vol_mute")
                        }
                    }
                }
            }
            .navigationTitle("RTX & PC")
        }
    }

    @ViewBuilder
    private var screenshotPreview: some View {
        #if canImport(UIKit)
        if let data = state.screenshotData, let img = UIImage(data: data) {
            Image(uiImage: img)
                .resizable()
                .scaledToFit()
                .clipShape(RoundedRectangle(cornerRadius: 8))
        } else {
            Text("Apasă Actualizează pentru a captura ecranul.").font(.caption).foregroundStyle(.secondary)
        }
        #else
        Text("Preview disponibil pe iPhone.").font(.caption).foregroundStyle(.secondary)
        #endif
    }

    private func keyBtn(_ label: String, key: String) -> some View {
        Button(label) { Task { await state.sendPCAction(.keyPress, argument: key) } }
            .buttonStyle(.bordered)
            .controlSize(.small)
    }
}
