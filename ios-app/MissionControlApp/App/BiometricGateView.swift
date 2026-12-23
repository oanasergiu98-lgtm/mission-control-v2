import LocalAuthentication
import SwiftUI

/// Protects Mission Control with Face ID / Touch ID / device passcode.
struct BiometricGateView<Content: View>: View {
    @Environment(\.scenePhase) private var scenePhase
    let isEnabled: Bool
    @ViewBuilder let content: () -> Content

    @State private var isUnlocked = false
    @State private var errorMessage: String?

    var body: some View {
        Group {
            if !isEnabled || isUnlocked {
                content()
            } else {
                lockScreen
            }
        }
        .task {
            if isEnabled && !isUnlocked {
                await authenticate()
            }
        }
        .onChange(of: scenePhase) { _, newPhase in
            if newPhase == .background && isEnabled {
                isUnlocked = false
            }
        }
    }

    private var lockScreen: some View {
        VStack(spacing: 20) {
            Image(systemName: "faceid")
                .font(.system(size: 56))
                .foregroundStyle(.cyan)
            Text("Mission Control v2")
                .font(.title2.bold())
            Text("Autentifică-te pentru a accesa controlul PC-ului și aprobările.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 32)
            if let errorMessage {
                Text(errorMessage)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 24)
            }
            Button {
                Task { await authenticate() }
            } label: {
                Label("Deblochează cu Face ID", systemImage: "lock.open.fill")
                    .frame(maxWidth: 240)
            }
            .buttonStyle(.borderedProminent)
            .tint(.cyan)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.black.ignoresSafeArea())
    }

    private func authenticate() async {
        errorMessage = nil
        let context = LAContext()
        var authError: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: &authError) else {
            errorMessage = authError?.localizedDescription ?? "Autentificarea biometrică nu este disponibilă."
            isUnlocked = true
            return
        }
        do {
            let success = try await context.evaluatePolicy(
                .deviceOwnerAuthentication,
                localizedReason: "Deblochează Mission Control v2"
            )
            isUnlocked = success
        } catch {
            errorMessage = "Autentificare anulată sau eșuată."
        }
    }
}
