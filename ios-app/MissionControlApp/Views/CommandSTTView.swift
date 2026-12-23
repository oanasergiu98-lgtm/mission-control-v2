import SwiftUI

struct CommandSTTView: View {
    @Environment(AppState.self) private var state
    @State private var recorder = AudioRecorderManager()

    @State private var promptText = ""
    @State private var route: TaskRouteOption = .auto
    @State private var provider: AIProviderOption = .auto
    @State private var requireApproval = false
    @State private var autoDispatchVoice = false

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                Form {
                    Section("Configurare Task") {
                        Picker("Rută", selection: $route) {
                            ForEach(TaskRouteOption.allCases) { r in
                                Text(r.title).tag(r)
                            }
                        }
                        Picker("Provider AI", selection: $provider) {
                            ForEach(AIProviderOption.allCases) { p in
                                Text(p.title).tag(p)
                            }
                        }
                        Toggle("Cere aprobare manuală", isOn: $requireApproval)
                        Toggle("Trimite dictarea direct", isOn: $autoDispatchVoice)
                    }

                    Section("Comandă / Prompt") {
                        TextEditor(text: $promptText)
                            .frame(minHeight: 84)
                        HStack {
                            Button {
                                Task {
                                    if let audio = await recorder.toggleRecording() {
                                        await state.sendVoiceAudio(audio, autoDispatch: autoDispatchVoice)
                                        if !state.lastTranscript.isEmpty && !autoDispatchVoice {
                                            promptText = state.lastTranscript
                                        }
                                    }
                                }
                            } label: {
                                Label(
                                    recorder.isRecording ? "Oprește" : "Dictează",
                                    systemImage: recorder.isRecording ? "stop.circle.fill" : "mic.fill"
                                )
                            }
                            .buttonStyle(.bordered)
                            .tint(recorder.isRecording ? .red : .cyan)

                            Spacer()

                            if !state.activeTaskID.isEmpty {
                                Button("Stop") { Task { await state.cancelActiveTask() } }
                                    .buttonStyle(.bordered)
                                    .tint(.orange)
                            }

                            Button("Trimite") {
                                let text = promptText
                                promptText = ""
                                Task {
                                    await state.sendCommand(
                                        text: text,
                                        route: route,
                                        provider: provider,
                                        requireApproval: requireApproval
                                    )
                                }
                            }
                            .buttonStyle(.borderedProminent)
                            .disabled(promptText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        }
                        if let recErr = recorder.errorMessage {
                            Text(recErr).font(.caption).foregroundStyle(.red)
                        }
                    }

                    Section("Log-uri live (\(state.logs.count))") {
                        if state.logs.isEmpty {
                            Text("Stream-ul live gRPC va apărea aici.").foregroundStyle(.secondary)
                        } else {
                            ForEach(state.logs.reversed()) { entry in
                                VStack(alignment: .leading, spacing: 2) {
                                    Text("[\(entry.status.label)] \(entry.source)")
                                        .font(.caption2.bold())
                                        .foregroundStyle(colorFor(entry.status))
                                    Text(entry.message)
                                        .font(.system(.caption, design: .monospaced))
                                }
                            }
                        }
                    }
                }
            }
            .navigationTitle("Command & STT")
        }
    }

    private func colorFor(_ status: TaskStatusOption) -> Color {
        switch status {
        case .done: return .green
        case .error: return .red
        case .awaitingApproval: return .orange
        case .running: return .cyan
        default: return .secondary
        }
    }
}
