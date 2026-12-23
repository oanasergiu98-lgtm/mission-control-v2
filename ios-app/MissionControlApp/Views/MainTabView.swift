import SwiftUI

struct MainTabView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        TabView {
            DashboardView()
                .tabItem { Label("Dashboard", systemImage: "gauge.with.dots.needle.33percent") }

            TelemetryRTXView()
                .tabItem { Label("RTX & PC", systemImage: "cpu") }

            CommandSTTView()
                .tabItem { Label("Command", systemImage: "terminal") }

            ApprovalsView()
                .tabItem { Label("Approvals", systemImage: "checkmark.shield") }
                .badge(state.pendingApprovalCount)

            SettingsView()
                .tabItem { Label("Settings", systemImage: "gearshape") }
        }
        .tint(.cyan)
    }
}
