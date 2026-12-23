import SwiftUI

struct GeminiSidebarView: View {
    @Environment(ChatState.self) private var chat
    @Environment(AppState.self) private var appState
    let onClose: () -> Void
    let onOpenMission: () -> Void
    let onOpenSettings: () -> Void

    @State private var renamingConv: ChatConversation?
    @State private var renameText = ""

    private let groupOrder = ["Azi", "Ieri", "Ultimele 7 zile", "Mai vechi"]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text("MISSION CONTROL")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                Spacer()
                Button(action: onClose) {
                    Image(systemName: "xmark")
                        .font(.subheadline)
                        .padding(8)
                }
            }
            .padding(.horizontal, 14)
            .padding(.top, 10)

            Button {
                chat.newChat()
                onClose()
            } label: {
                HStack(spacing: 10) {
                    Image(systemName: "plus")
                        .font(.body.weight(.semibold))
                    Text("Chat nou")
                        .font(.subheadline.weight(.medium))
                    Spacer()
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 11)
                .background(chat.isDarkMode ? Color.gemDarkBg : Color.white, in: Capsule())
            }
            .buttonStyle(.plain)
            .padding(.horizontal, 14)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("DOMENIILE MELE")
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(.secondary)
                            .padding(.horizontal, 10)

                        ForEach(chat.domains) { dom in
                            let isActive = dom.domainID == chat.activeDomainID
                            Button {
                                chat.selectDomain(dom)
                                onClose()
                            } label: {
                                HStack(spacing: 10) {
                                    Text(dom.icon)
                                    Text(dom.name)
                                        .font(.subheadline.weight(isActive ? .semibold : .regular))
                                        .lineLimit(1)
                                    Spacer()
                                }
                                .padding(.horizontal, 12)
                                .padding(.vertical, 10)
                                .background(
                                    isActive ? Color.blue.opacity(0.20) : Color.clear,
                                    in: RoundedRectangle(cornerRadius: 12)
                                )
                                .foregroundStyle(isActive ? Color.blue : .primary)
                            }
                            .buttonStyle(.plain)
                        }
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("RECENTE")
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(.secondary)
                            .padding(.horizontal, 10)

                        if chat.conversations.isEmpty {
                            Text("Nicio conversație încă.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .padding(.horizontal, 12)
                        } else {
                            ForEach(groupOrder, id: \.self) { grp in
                                let items = chat.conversations.filter { ($0.group ?? "Azi") == grp }
                                if !items.isEmpty {
                                    Text(grp)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                        .padding(.horizontal, 12)
                                        .padding(.top, 4)

                                    ForEach(items) { conv in
                                        Button {
                                            Task {
                                                await chat.openConversation(conv)
                                                onClose()
                                            }
                                        } label: {
                                            Text(conv.title)
                                                .font(.subheadline)
                                                .lineLimit(1)
                                                .frame(maxWidth: .infinity, alignment: .leading)
                                                .padding(.horizontal, 12)
                                                .padding(.vertical, 8)
                                                .background(
                                                    conv.conversationID == chat.activeConversationID
                                                        ? (chat.isDarkMode ? Color.gemDarkHover : Color.gray.opacity(0.2))
                                                        : Color.clear,
                                                    in: RoundedRectangle(cornerRadius: 10)
                                                )
                                        }
                                        .buttonStyle(.plain)
                                        .contextMenu {
                                            Button {
                                                renameText = conv.title
                                                renamingConv = conv
                                            } label: { Label("Redenumește", systemImage: "pencil") }
                                            Button(role: .destructive) {
                                                Task { await chat.deleteConversation(conv) }
                                            } label: { Label("Șterge", systemImage: "trash") }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                .padding(.horizontal, 10)
                .padding(.bottom, 16)
            }

            Divider()

            VStack(spacing: 4) {
                Button {
                    onClose()
                    onOpenMission()
                } label: {
                    HStack(spacing: 12) {
                        Text("🖥️")
                        Text("PC, RTX & Aprobări")
                            .font(.subheadline)
                        Spacer()
                        if appState.pendingApprovalCount > 0 {
                            Text("\(appState.pendingApprovalCount)")
                                .font(.caption2.bold())
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Color.orange.opacity(0.25), in: Capsule())
                                .foregroundStyle(.orange)
                        }
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                }
                .buttonStyle(.plain)

                Button {
                    onClose()
                    onOpenSettings()
                } label: {
                    HStack(spacing: 12) {
                        Text("⚙️")
                        Text("Setări")
                            .font(.subheadline)
                        Spacer()
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                }
                .buttonStyle(.plain)
            }
            .padding(.vertical, 8)
        }
        .frame(width: 286)
        .background(chat.isDarkMode ? Color.gemDarkSurface : Color.gemLightSurface)
        .alert("Redenumește conversația", isPresented: Binding(
            get: { renamingConv != nil },
            set: { if !$0 { renamingConv = nil } }
        )) {
            TextField("Titlu nou", text: $renameText)
            Button("Anulează", role: .cancel) { renamingConv = nil }
            Button("Salvează") {
                if let c = renamingConv {
                    let t = renameText
                    Task { await chat.renameConversation(c, to: t) }
                }
                renamingConv = nil
            }
        }
    }
}
