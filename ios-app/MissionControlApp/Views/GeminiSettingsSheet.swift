import SwiftUI

struct GeminiSettingsSheet: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppState.self) private var appState
    @Environment(ChatState.self) private var chat

    @State private var geminiKey = ""
    @State private var geminiModel = ""
    @State private var xaiKey = ""
    @State private var xaiModel = ""
    @State private var selectedDomainID = "social"
    @State private var domainPrompt = ""
    @State private var feedback = ""

    var body: some View {
        @Bindable var bindApp = appState
        @Bindable var bindChat = chat
        NavigationStack {
            Form {
                Section("Aspect") {
                    Toggle("Dark Mode (#131314)", isOn: $bindChat.isDarkMode)
                }

                Section("Conexiune PC (Tailscale)") {
                    TextField("IP PC (ex: 100.119.182.46)", text: $bindApp.host)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Stepper("Port gRPC: \(appState.port)", value: $bindApp.port, in: 1...65535)
                    Stepper("Port Web AI: \(chat.webPort)", value: $bindChat.webPort, in: 1...65535)
                    Toggle("Folosește TLS", isOn: $bindApp.useTLS)
                    SecureField("Parolă / GRPC_AUTH_TOKEN", text: $bindApp.authToken)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Toggle("Protecție Face ID", isOn: $bindApp.faceIDEnabled)
                    Button("Salvează & Conectează") {
                        Task {
                            await appState.connectAndPing()
                            await chat.bootstrap(host: appState.host, useTLS: appState.useTLS, token: appState.authToken)
                            await chat.loadSettings()
                            syncLoadedSettings()
                            feedback = appState.isConnected ? "Conectat ✓" : (appState.lastError ?? "Eroare")
                        }
                    }
                }

                Section("Modele & Chei AI (salvate în .env)") {
                    SecureField(
                        chat.webSettings?.geminiKeySet == true ? "Gemini Key (setată — lasă gol)" : "Gemini API Key",
                        text: $geminiKey
                    )
                    TextField("Model Gemini (ex. din AI Studio)", text: $geminiModel)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()

                    SecureField(
                        chat.webSettings?.xaiKeySet == true ? "xAI Grok Key (setată — lasă gol)" : "xAI Grok API Key",
                        text: $xaiKey
                    )
                    TextField("Model Grok (ex. din xAI Console)", text: $xaiModel)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()

                    Button("Salvează modele & chei pe PC") {
                        Task {
                            do {
                                try await chat.saveSettings(
                                    geminiKey: geminiKey, geminiModel: geminiModel,
                                    xaiKey: xaiKey, xaiModel: xaiModel
                                )
                                geminiKey = ""; xaiKey = ""
                                feedback = "Modele salvate în .env ✓"
                            } catch {
                                feedback = "Eroare: \(error.localizedDescription)"
                            }
                        }
                    }
                }

                Section("System Prompt per Domeniu") {
                    Picker("Domeniu", selection: $selectedDomainID) {
                        ForEach(chat.domains) { d in
                            Text("\(d.icon) \(d.name)").tag(d.domainID)
                        }
                    }
                    .onChange(of: selectedDomainID) { _, newID in
                        domainPrompt = chat.domains.first(where: { $0.domainID == newID })?.systemPrompt ?? ""
                    }
                    TextEditor(text: $domainPrompt)
                        .frame(minHeight: 110)
                        .font(.footnote)
                    Button("Salvează prompt domeniu") {
                        Task {
                            do {
                                try await chat.updateDomainPrompt(domainID: selectedDomainID, prompt: domainPrompt)
                                feedback = "System prompt actualizat ✓"
                            } catch {
                                feedback = "Eroare: \(error.localizedDescription)"
                            }
                        }
                    }
                }

                if !feedback.isEmpty {
                    Section {
                        Text(feedback).font(.footnote).foregroundStyle(.cyan)
                    }
                }
            }
            .navigationTitle("Setări")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Gata") { dismiss() }
                }
            }
            .task {
                await chat.loadSettings()
                syncLoadedSettings()
            }
        }
    }

    private func syncLoadedSettings() {
        if let s = chat.webSettings {
            geminiModel = s.geminiModel
            xaiModel = s.xaiModel
        }
        selectedDomainID = chat.activeDomainID
        domainPrompt = chat.activeDomain.systemPrompt
    }
}
