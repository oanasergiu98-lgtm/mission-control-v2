import SwiftUI

@main
struct MissionControlApp: App {
    @State private var appState = AppState()
    @State private var chatState = ChatState()

    var body: some Scene {
        WindowGroup {
            BiometricGateView(isEnabled: appState.faceIDEnabled) {
                GeminiRootView()
                    .environment(appState)
                    .environment(chatState)
            }
            .preferredColorScheme(chatState.isDarkMode ? .dark : .light)
            .task {
                if !appState.authToken.isEmpty {
                    await appState.connectAndPing()
                    await chatState.bootstrap(
                        host: appState.host,
                        useTLS: appState.useTLS,
                        token: appState.authToken
                    )
                }
            }
        }
    }
}
