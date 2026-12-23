import Foundation
import Observation

@MainActor
@Observable
final class AppState {
    var host: String
    var port: Int
    var useTLS: Bool
    var faceIDEnabled: Bool
    var authToken: String

    var isConnected = false
    var isBusy = false
    var statusMessage = "Deconectat"
    var lastError: String?

    var health: ServerHealth?
    var logs: [LogEntry] = []
    var activeTaskID: String = ""
    var telemetry: TelemetryData?
    var screenshotData: Data?
    var approvals: [ApprovalCard] = []
    var posts: [SocialPostItem] = []
    var inbox: [InboxMessageItem] = []
    var lastTranscript: String = ""

    private let transport: MissionControlTransport
    private var eventTask: Task<Void, Never>?
    private var telemetryTask: Task<Void, Never>?

    var pendingApprovalCount: Int {
        approvals.filter { $0.status == 1 }.count
    }

    init(transport: MissionControlTransport = GRPCMissionControlTransport()) {
        self.transport = transport
        let defaults = UserDefaults.standard
        self.host = defaults.string(forKey: "mc_host") ?? "100.119.182.46"
        let savedPort = defaults.integer(forKey: "mc_port")
        self.port = savedPort > 0 ? savedPort : 50051
        self.useTLS = defaults.bool(forKey: "mc_use_tls")
        self.faceIDEnabled = defaults.object(forKey: "mc_faceid") == nil ? true : defaults.bool(forKey: "mc_faceid")
        self.authToken = KeychainStore.loadToken()
    }

    func saveSettings() async {
        let defaults = UserDefaults.standard
        defaults.set(host.trimmingCharacters(in: .whitespaces), forKey: "mc_host")
        defaults.set(port, forKey: "mc_port")
        defaults.set(useTLS, forKey: "mc_use_tls")
        defaults.set(faceIDEnabled, forKey: "mc_faceid")
        KeychainStore.saveToken(authToken)
        await transport.updateConfig(ConnectionConfig(host: host, port: port, useTLS: useTLS, authToken: authToken))
    }

    func clearToken() {
        authToken = ""
        KeychainStore.deleteToken()
    }

    func connectAndPing() async {
        isBusy = true
        lastError = nil
        await saveSettings()
        do {
            let result = try await transport.ping()
            health = result
            isConnected = result.ok
            statusMessage = result.ok ? "Conectat v\(result.serverVersion)" : "Server nepregătit"
            if result.ok {
                startStreams()
                await refreshApprovals()
                await refreshSocialAndInbox()
            }
        } catch {
            isConnected = false
            statusMessage = "Eroare conexiune"
            lastError = error.localizedDescription
        }
        isBusy = false
    }

    func startStreams() {
        stopStreams()
        eventTask = Task { [weak self] in
            guard let self else { return }
            do {
                for try await entry in self.transport.streamEvents(taskID: "", sessionID: "") {
                    self.logs.append(entry)
                    if self.logs.count > 200 { self.logs.removeFirst(self.logs.count - 200) }
                }
            } catch {
                if !Task.isCancelled { self.lastError = "Stream events: \(error.localizedDescription)" }
            }
        }
        telemetryTask = Task { [weak self] in
            guard let self else { return }
            do {
                for try await snap in self.transport.streamTelemetry(intervalMS: 2000) {
                    self.telemetry = snap
                }
            } catch {
                if !Task.isCancelled { self.lastError = "Telemetrie: \(error.localizedDescription)" }
            }
        }
    }

    func stopStreams() {
        eventTask?.cancel(); eventTask = nil
        telemetryTask?.cancel(); telemetryTask = nil
    }

    func sendCommand(text: String, route: TaskRouteOption, provider: AIProviderOption, requireApproval: Bool) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        do {
            let ack = try await transport.sendCommand(text: trimmed, sessionID: "ios-main", route: route, provider: provider, requireApproval: requireApproval)
            activeTaskID = ack.taskID
            statusMessage = "Trimis: \(ack.taskID)"
        } catch {
            lastError = error.localizedDescription
        }
    }

    func cancelActiveTask() async {
        guard !activeTaskID.isEmpty else { return }
        do {
            _ = try await transport.cancelTask(taskID: activeTaskID)
            activeTaskID = ""
        } catch {
            lastError = error.localizedDescription
        }
    }

    func captureScreenshot() async {
        do {
            screenshotData = try await transport.captureScreenshot(maxWidth: 1280, jpegQuality: 75)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func sendPCAction(_ action: PCActionOption, argument: String = "") async {
        do {
            let res = try await transport.executePCAction(action, argument: argument, x: 0, y: 0)
            statusMessage = res.ok ? res.output : res.error
            if !res.approvalID.isEmpty { await refreshApprovals() }
        } catch {
            lastError = error.localizedDescription
        }
    }

    func sendVoiceAudio(_ data: Data, autoDispatch: Bool) async {
        do {
            let res = try await transport.transcribeAudio(data: data, mimeType: "audio/m4a", languageHint: "ro", autoDispatch: autoDispatch, sessionID: "ios-voice")
            lastTranscript = res.text
            if !res.dispatchedTaskID.isEmpty { activeTaskID = res.dispatchedTaskID }
            if !res.error.isEmpty { lastError = res.error }
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshApprovals() async {
        do { approvals = try await transport.listApprovals(statusFilter: 0) }
        catch { lastError = error.localizedDescription }
    }

    func resolveApproval(id: String, decision: ApprovalDecisionOption, editedJSON: String = "") async {
        do {
            _ = try await transport.resolveApproval(approvalID: id, decision: decision, editedPayloadJSON: editedJSON, note: "iOS")
            await refreshApprovals()
            await refreshSocialAndInbox()
        } catch { lastError = error.localizedDescription }
    }

    func refreshSocialAndInbox() async {
        do {
            posts = try await transport.listPosts(platform: .all)
            inbox = try await transport.listInbox(platform: .all, statusFilter: "")
        } catch { lastError = error.localizedDescription }
    }

    func syncInbox() async {
        do {
            let res = try await transport.syncInbox(platform: .all)
            statusMessage = "Inbox: \(res.newCount) noi / \(res.fetchedCount) citite"
            await refreshSocialAndInbox()
        } catch { lastError = error.localizedDescription }
    }

    func replyAllInbox() async {
        do {
            let res = try await transport.replyInbox(itemID: "", replyAll: true, platform: .all, customReplyText: "", autoSend: true)
            statusMessage = "Răspunsuri procesate: \(res.processedCount)"
            await refreshSocialAndInbox()
        } catch { lastError = error.localizedDescription }
    }
}
