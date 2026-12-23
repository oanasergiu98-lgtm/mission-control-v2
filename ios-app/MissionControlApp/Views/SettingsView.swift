import SwiftUI

struct SettingsView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        @Bindable var bindableState = state
        NavigationStack {
            Form {
                Section("Server PC (Tailscale / WireGuard)") {
                    TextField("IP PC (ex: 100.x.x.x)", text: $bindableState.host)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Stepper("Port: \(state.port)", value: $bindableState.port, in: 1...65535)
                    Toggle("Folosește TLS (mTLS / HTTPS)", isOn: $bindableState.useTLS)
                }

                Section("Autentificare (iOS Keychain)") {
                    SecureField("GRPC_AUTH_TOKEN", text: $bindableState.authToken)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Șterge Token din Keychain", role: .destructive) {
                        state.clearToken()
                    }
                }

                Section("Securitate") {
                    Toggle("Protejează aplicația cu Face ID", isOn: $bindableState.faceIDEnabled)
                }

                Section {
                    Button {
                        Task { await state.connectAndPing() }
                    } label: {
                        HStack {
                            Spacer()
                            if state.isBusy {
                                ProgressView().padding(.trailing, 6)
                            }
                            Text("Salvează & Testează conexiunea (Ping)")
                                .bold()
                            Spacer()
                        }
                    }
                    if let err = state.lastError {
                        Text(err).font(.caption).foregroundStyle(.red)
                    } else if state.isConnected {
                        Label(state.statusMessage, systemImage: "checkmark.circle.fill")
                            .foregroundStyle(.green)
                    }
                }
            }
            .navigationTitle("Settings")
        }
    }
}
