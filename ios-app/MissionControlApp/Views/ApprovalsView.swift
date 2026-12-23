import SwiftUI

struct ApprovalsView: View {
    @Environment(AppState.self) private var state
    @State private var selectedSegment = 0
    @State private var editingItem: ApprovalCard?
    @State private var editedJSON = ""

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                Picker("Secțiune", selection: $selectedSegment) {
                    Text("Aprobări (\(state.pendingApprovalCount))").tag(0)
                    Text("Postări").tag(1)
                    Text("Inbox").tag(2)
                }
                .pickerStyle(.segmented)
                .padding()

                List {
                    if selectedSegment == 0 {
                        approvalsList
                    } else if selectedSegment == 1 {
                        postsList
                    } else {
                        inboxList
                    }
                }
                .refreshable {
                    await state.refreshApprovals()
                    await state.refreshSocialAndInbox()
                }
            }
            .navigationTitle("Approvals & Social")
            .sheet(item: $editingItem) { item in
                NavigationStack {
                    Form {
                        Section("Payload JSON") {
                            TextEditor(text: $editedJSON)
                                .font(.system(.footnote, design: .monospaced))
                                .frame(minHeight: 180)
                        }
                    }
                    .navigationTitle("Editează & Aprobă")
                    .toolbar {
                        ToolbarItem(placement: .cancellationAction) {
                            Button("Anulează") { editingItem = nil }
                        }
                        ToolbarItem(placement: .confirmationAction) {
                            Button("Aprobă") {
                                let id = item.id
                                let json = editedJSON
                                editingItem = nil
                                Task { await state.resolveApproval(id: id, decision: .editAndApprove, editedJSON: json) }
                            }
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var approvalsList: some View {
        if state.approvals.isEmpty {
            Text("Nicio aprobare în coadă.").foregroundStyle(.secondary)
        } else {
            ForEach(state.approvals) { item in
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text(item.platform.title).font(.caption.bold()).foregroundStyle(.cyan)
                        Text(item.kind).font(.caption2).foregroundStyle(.secondary)
                        Spacer()
                        Text(statusLabel(item.status)).font(.caption2.bold())
                    }
                    Text(item.summary).font(.subheadline)
                    if item.status == 1 {
                        HStack {
                            Button("Aprobă") {
                                Task { await state.resolveApproval(id: item.id, decision: .approve) }
                            }
                            .buttonStyle(.borderedProminent).tint(.green)
                            Button("Editează") {
                                editedJSON = item.payloadJSON
                                editingItem = item
                            }
                            .buttonStyle(.bordered)
                            Button("Respinge") {
                                Task { await state.resolveApproval(id: item.id, decision: .reject) }
                            }
                            .buttonStyle(.bordered).tint(.red)
                        }
                        .controlSize(.small)
                    }
                }
                .padding(.vertical, 4)
            }
        }
    }

    @ViewBuilder
    private var postsList: some View {
        if state.posts.isEmpty {
            Text("Nicio postare salvată.").foregroundStyle(.secondary)
        } else {
            ForEach(state.posts) { post in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text("\(post.platform.title) • \(post.postType)").font(.caption.bold()).foregroundStyle(.cyan)
                        Spacer()
                        Text(post.status).font(.caption2).foregroundStyle(.secondary)
                    }
                    Text(post.caption).font(.footnote)
                }
            }
        }
    }

    @ViewBuilder
    private var inboxList: some View {
        HStack {
            Button("Sync Inbox") { Task { await state.syncInbox() } }
                .buttonStyle(.bordered)
            Spacer()
            Button("Reply All") { Task { await state.replyAllInbox() } }
                .buttonStyle(.borderedProminent)
        }
        if state.inbox.isEmpty {
            Text("Inbox gol.").foregroundStyle(.secondary)
        } else {
            ForEach(state.inbox) { msg in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text("\(msg.platform.title) • \(msg.senderName)").font(.caption.bold()).foregroundStyle(.cyan)
                        Spacer()
                        Text(msg.status).font(.caption2).foregroundStyle(.secondary)
                    }
                    Text(msg.incomingText).font(.footnote)
                    if !msg.draftReply.isEmpty {
                        Text("↳ \(msg.draftReply)").font(.caption).foregroundStyle(.green)
                    }
                }
            }
        }
    }

    private func statusLabel(_ code: Int) -> String {
        switch code {
        case 1: return "PENDING"
        case 2: return "APPROVED"
        case 3: return "REJECTED"
        default: return "EXPIRED"
        }
    }
}
