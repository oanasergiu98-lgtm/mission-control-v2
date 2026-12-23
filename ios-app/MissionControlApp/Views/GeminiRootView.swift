import SwiftUI

struct GeminiRootView: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatState.self) private var chat
    @State private var recorder = AudioRecorderManager()

    @State private var promptText = ""
    @State private var showSidebar = false
    @State private var showSettings = false
    @State private var showMission = false

    var body: some View {
        ZStack(alignment: .leading) {
            VStack(spacing: 0) {
                topBar
                chatArea
                pillInputBar
            }
            .background(chat.isDarkMode ? Color.gemDarkBg : Color.white)

            if showSidebar {
                Color.black.opacity(0.45)
                    .ignoresSafeArea()
                    .onTapGesture { withAnimation(.spring(duration: 0.25)) { showSidebar = false } }

                GeminiSidebarView(
                    onClose: { withAnimation(.spring(duration: 0.25)) { showSidebar = false } },
                    onOpenMission: { showMission = true },
                    onOpenSettings: { showSettings = true }
                )
                .transition(.move(edge: .leading))
                .zIndex(2)
            }
        }
        .sheet(isPresented: $showSettings) {
            GeminiSettingsSheet()
        }
        .sheet(isPresented: $showMission) {
            NavigationStack {
                TabView {
                    TelemetryRTXView()
                        .tabItem { Label("RTX & PC", systemImage: "cpu") }
                    ApprovalsView()
                        .tabItem { Label("Aprobări", systemImage: "checkmark.shield") }
                        .badge(appState.pendingApprovalCount)
                }
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Închide") { showMission = false }
                    }
                }
            }
        }
    }

    private var topBar: some View {
        HStack(spacing: 10) {
            Button {
                withAnimation(.spring(duration: 0.25)) { showSidebar = true }
            } label: {
                Image(systemName: "line.3.horizontal")
                    .font(.title3)
                    .padding(8)
            }
            .buttonStyle(.plain)

            HStack(spacing: 6) {
                Text(chat.activeDomain.icon)
                Text(chat.activeDomain.name)
                    .font(.subheadline.weight(.medium))
                    .lineLimit(1)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(chat.isDarkMode ? Color.gemDarkSurface : Color.gemLightSurface, in: Capsule())

            Spacer()

            Circle()
                .fill(appState.isConnected ? Color.green : Color.orange)
                .frame(width: 8, height: 8)

            Button { chat.toggleTheme() } label: {
                Text(chat.isDarkMode ? "🌙" : "☀️")
                    .padding(6)
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
    }

    private var chatArea: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let banner = chat.errorBanner {
                        Text(banner)
                            .font(.caption)
                            .foregroundStyle(.orange)
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(Color.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
                    }

                    if chat.messages.isEmpty {
                        welcomeView
                    } else {
                        ForEach(chat.messages) { msg in
                            GeminiMessageView(message: msg, isDark: chat.isDarkMode)
                                .id(msg.id)
                        }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .onChange(of: chat.messages.last?.content) { _, _ in
                if let lastID = chat.messages.last?.id {
                    withAnimation { proxy.scrollTo(lastID, anchor: .bottom) }
                }
            }
        }
    }

    private var welcomeView: some View {
        VStack(alignment: .leading, spacing: 16) {
            Spacer().frame(height: 16)
            Text("Salut, Sergiu")
                .font(.system(size: 38, weight: .semibold))
                .foregroundStyle(Color.gemGradient)
            Text("Cu ce începem în **\(chat.activeDomain.name)**?")
                .font(.title3)
                .foregroundStyle(.secondary)

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 12) {
                ForEach(chat.activeDomain.suggestions.prefix(4), id: \.self) { card in
                    Button {
                        promptText = card
                    } label: {
                        Text(card)
                            .font(.subheadline)
                            .foregroundStyle(.primary)
                            .multilineTextAlignment(.leading)
                            .frame(maxWidth: .infinity, minHeight: 82, alignment: .topLeading)
                            .padding(14)
                            .background(
                                chat.isDarkMode ? Color.gemDarkSurface : Color.gemLightSurface,
                                in: RoundedRectangle(cornerRadius: 18)
                            )
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.top, 8)
        }
    }

    private var pillInputBar: some View {
        VStack(spacing: 6) {
            VStack(spacing: 10) {
                TextField("Întreabă Gemini, Grok sau combină-le…", text: $promptText, axis: .vertical)
                    .lineLimit(1...6)
                    .font(.body)
                    .padding(.horizontal, 4)

                HStack(spacing: 8) {
                    HStack(spacing: 2) {
                        ForEach(ExecutionModeOption.allCases) { opt in
                            let selected = chat.mode == opt
                            Button {
                                chat.mode = opt
                            } label: {
                                Text(opt.shortTitle)
                                    .font(.caption2.weight(.semibold))
                                    .padding(.horizontal, 9)
                                    .padding(.vertical, 6)
                                    .background(
                                        selected
                                            ? AnyShapeStyle(Color.blue.opacity(chat.isDarkMode ? 0.30 : 0.18))
                                            : AnyShapeStyle(Color.clear),
                                        in: Capsule()
                                    )
                                    .foregroundStyle(selected ? Color.blue : Color.secondary)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(3)
                    .background(chat.isDarkMode ? Color.gemDarkBg : Color.white, in: Capsule())

                    Spacer()

                    Button {
                        Task {
                            if let audio = await recorder.toggleRecording() {
                                await appState.sendVoiceAudio(audio, autoDispatch: false)
                                if !appState.lastTranscript.isEmpty { promptText = appState.lastTranscript }
                            }
                        }
                    } label: {
                        Image(systemName: recorder.isRecording ? "stop.circle.fill" : "mic.fill")
                            .font(.body)
                            .foregroundStyle(recorder.isRecording ? .red : .secondary)
                            .padding(8)
                    }
                    .buttonStyle(.plain)

                    Button {
                        let text = promptText
                        promptText = ""
                        Task { await chat.sendMessage(text) }
                    } label: {
                        Image(systemName: "arrow.up")
                            .font(.body.bold())
                            .foregroundStyle(.white)
                            .frame(width: 34, height: 34)
                            .background(Color.blue, in: Circle())
                    }
                    .disabled(promptText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || chat.isStreaming)
                    .opacity(promptText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || chat.isStreaming ? 0.45 : 1)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 14)
            .padding(.bottom, 10)
            .background(chat.isDarkMode ? Color.gemDarkSurface : Color.gemLightSurface, in: RoundedRectangle(cornerRadius: 28))
            .overlay(
                RoundedRectangle(cornerRadius: 28)
                    .stroke(Color.gray.opacity(chat.isDarkMode ? 0.25 : 0.2), lineWidth: 1)
            )
            .padding(.horizontal, 12)
            .padding(.bottom, 8)
        }
    }
}
