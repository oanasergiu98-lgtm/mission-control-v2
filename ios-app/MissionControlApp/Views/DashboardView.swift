import SwiftUI

struct DashboardView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        NavigationStack {
            List {
                Section {
                    HStack {
                        Circle()
                            .fill(state.isConnected ? Color.green : Color.red)
                            .frame(width: 12, height: 12)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(state.statusMessage).font(.headline)
                            Text("\(state.host):\(state.port) • \(state.useTLS ? "TLS" : "Tailscale/Plain")")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("Ping") { Task { await state.connectAndPing() } }
                            .buttonStyle(.borderedProminent)
                            .controlSize(.small)
                    }
                    if let err = state.lastError {
                        Text(err).font(.caption).foregroundStyle(.red)
                    }
                } header: {
                    Text("Conexiune gRPC")
                }

                if let health = state.health {
                    Section("Server Health") {
                        LabeledContent("Versiune", value: health.serverVersion)
                        LabeledContent("Redis Queue", value: health.redisConnected ? "Online" : "Fallback Memory")
                        LabeledContent("SQLite", value: health.sqliteConnected ? "OK" : "Eroare")
                        LabeledContent("Gemini Model (.env)", value: health.activeGeminiModel.isEmpty ? "Neconfigurat" : health.activeGeminiModel)
                        LabeledContent("Grok Model (.env)", value: health.activeGrokModel.isEmpty ? "Neconfigurat" : health.activeGrokModel)
                    }
                }

                Section("Acțiuni rapide") {
                    LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
                        quickButton("Screenshot", icon: "camera.viewfinder") {
                            Task { await state.captureScreenshot() }
                        }
                        quickButton("Sync Inbox", icon: "tray.and.arrow.down") {
                            Task { await state.syncInbox() }
                        }
                        quickButton("Free VRAM", icon: "memorychip") {
                            Task { await state.sendPCAction(.comfyFreeVRAM) }
                        }
                        quickButton("Lock PC", icon: "lock.fill") {
                            Task { await state.sendPCAction(.lockScreen) }
                        }
                    }
                    .padding(.vertical, 4)
                }

                Section("Evenimente recente") {
                    if state.logs.isEmpty {
                        Text("Niciun eveniment live încă.").foregroundStyle(.secondary)
                    } else {
                        ForEach(state.logs.suffix(8).reversed()) { entry in
                            VStack(alignment: .leading, spacing: 2) {
                                HStack {
                                    Text(entry.status.label)
                                        .font(.caption2.bold())
                                        .foregroundStyle(.cyan)
                                    Text(entry.source)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                    Spacer()
                                    Text(entry.timestamp, style: .time)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                                Text(entry.message).font(.footnote)
                            }
                        }
                    }
                }
            }
            .navigationTitle("Mission Control")
        }
    }

    private func quickButton(_ title: String, icon: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 6) {
                Image(systemName: icon).font(.title3)
                Text(title).font(.caption.bold())
            }
            .frame(maxWidth: .infinity, minHeight: 58)
            .background(Color.secondary.opacity(0.15), in: RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain)
    }
}
