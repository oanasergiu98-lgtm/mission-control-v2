import SwiftUI

@main
struct MissionControlApp: App {
    @State private var appState = AppState()

    var body: some Scene {
        WindowGroup {
            BiometricGateView(isEnabled: appState.faceIDEnabled) {
                MainTabView()
                    .environment(appState)
            }
            .preferredColorScheme(.dark)
            .task {
                if !appState.authToken.isEmpty {
                    await appState.connectAndPing()
                }
            }
        }
    }
}
