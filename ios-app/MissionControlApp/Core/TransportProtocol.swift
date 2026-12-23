import Foundation

/// Transport protocol mirroring all 16 RPCs of mission_control.proto.
protocol MissionControlTransport: Sendable {
    func updateConfig(_ config: ConnectionConfig) async
    func ping() async throws -> ServerHealth
    func sendCommand(
        text: String,
        sessionID: String,
        route: TaskRouteOption,
        provider: AIProviderOption,
        requireApproval: Bool
    ) async throws -> CommandReceipt
    func cancelTask(taskID: String) async throws -> CommandReceipt
    func streamEvents(taskID: String, sessionID: String) -> AsyncThrowingStream<LogEntry, Error>
    func openControlChannel(
        outgoing: AsyncStream<ControlClientMessage>
    ) -> AsyncThrowingStream<ControlServerMessage, Error>
    func getTelemetry() async throws -> TelemetryData
    func streamTelemetry(intervalMS: UInt32) -> AsyncThrowingStream<TelemetryData, Error>
    func captureScreenshot(maxWidth: UInt32, jpegQuality: UInt32) async throws -> Data
    func executePCAction(
        _ action: PCActionOption,
        argument: String,
        x: Int32,
        y: Int32
    ) async throws -> PCActionResult
    func transcribeAudio(
        data: Data,
        mimeType: String,
        languageHint: String,
        autoDispatch: Bool,
        sessionID: String
    ) async throws -> TranscribeResult
    func listApprovals(statusFilter: Int) async throws -> [ApprovalCard]
    func resolveApproval(
        approvalID: String,
        decision: ApprovalDecisionOption,
        editedPayloadJSON: String,
        note: String
    ) async throws -> ApprovalCard
    func listPosts(platform: SocialPlatformOption) async throws -> [SocialPostItem]
    func syncInbox(platform: SocialPlatformOption) async throws -> SyncInboxResult
    func listInbox(platform: SocialPlatformOption, statusFilter: String) async throws -> [InboxMessageItem]
    func replyInbox(
        itemID: String,
        replyAll: Bool,
        platform: SocialPlatformOption,
        customReplyText: String,
        autoSend: Bool
    ) async throws -> ReplyInboxResult
}

/// Safe mock transport for Xcode SwiftUI Previews and pre-stub compilation.
actor PreviewMockTransport: MissionControlTransport {
    private var config = ConnectionConfig()

    func updateConfig(_ config: ConnectionConfig) async { self.config = config }

    func ping() async throws -> ServerHealth {
        ServerHealth(
            ok: true,
            serverVersion: "2.0.0-preview",
            redisConnected: false,
            sqliteConnected: true,
            activeGeminiModel: "",
            activeGrokModel: ""
        )
    }

    func sendCommand(
        text: String,
        sessionID: String,
        route: TaskRouteOption,
        provider: AIProviderOption,
        requireApproval: Bool
    ) async throws -> CommandReceipt {
        CommandReceipt(taskID: "preview_task", status: .queued, message: "Preview queued: \(text)")
    }

    func cancelTask(taskID: String) async throws -> CommandReceipt {
        CommandReceipt(taskID: taskID, status: .cancelled, message: "Preview cancelled")
    }

    nonisolated func streamEvents(taskID: String, sessionID: String) -> AsyncThrowingStream<LogEntry, Error> {
        AsyncThrowingStream { continuation in
            continuation.yield(LogEntry(
                id: UUID().uuidString,
                taskID: taskID,
                status: .running,
                source: "preview",
                message: "Add grpc-swift & generated stubs in Xcode for live streaming.",
                timestamp: .now
            ))
            continuation.finish()
        }
    }

    nonisolated func openControlChannel(
        outgoing: AsyncStream<ControlClientMessage>
    ) -> AsyncThrowingStream<ControlServerMessage, Error> {
        AsyncThrowingStream { continuation in continuation.finish() }
    }

    func getTelemetry() async throws -> TelemetryData {
        TelemetryData(
            hostname: "Preview-PC",
            ramUsedGB: 14.2,
            ramTotalGB: 32.0,
            ramPercent: 44,
            diskFreeGB: 210.0,
            diskTotalGB: 500.0,
            gpu: GpuData(available: true, name: "RTX Preview", utilizationPct: 12, vramUsedMB: 1024, vramTotalMB: 8192, temperatureC: 48),
            comfyUI: ComfyData(online: true, runningCount: 0, pendingCount: 0, url: "http://127.0.0.1:8188"),
            lanIP: "192.168.1.10",
            tailscaleIP: "100.64.0.1",
            redisQueueDepth: 0,
            timestamp: .now
        )
    }

    nonisolated func streamTelemetry(intervalMS: UInt32) -> AsyncThrowingStream<TelemetryData, Error> {
        AsyncThrowingStream { continuation in
            Task {
                if let snap = try? await self.getTelemetry() { continuation.yield(snap) }
                continuation.finish()
            }
        }
    }

    func captureScreenshot(maxWidth: UInt32, jpegQuality: UInt32) async throws -> Data { Data() }

    func executePCAction(_ action: PCActionOption, argument: String, x: Int32, y: Int32) async throws -> PCActionResult {
        PCActionResult(ok: true, output: "Preview action \(action.rawValue)", error: "", approvalID: "")
    }

    func transcribeAudio(data: Data, mimeType: String, languageHint: String, autoDispatch: Bool, sessionID: String) async throws -> TranscribeResult {
        TranscribeResult(ok: true, text: "[Preview STT] \(data.count) bytes captured.", dispatchedTaskID: "", error: "")
    }

    func listApprovals(statusFilter: Int) async throws -> [ApprovalCard] { [] }

    func resolveApproval(approvalID: String, decision: ApprovalDecisionOption, editedPayloadJSON: String, note: String) async throws -> ApprovalCard {
        ApprovalCard(id: approvalID, taskID: "", kind: "command", platform: .unspecified, summary: "Preview", payloadJSON: editedPayloadJSON, status: decision.rawValue, createdAt: .now)
    }

    func listPosts(platform: SocialPlatformOption) async throws -> [SocialPostItem] { [] }

    func syncInbox(platform: SocialPlatformOption) async throws -> SyncInboxResult {
        SyncInboxResult(fetchedCount: 0, newCount: 0, errors: [])
    }

    func listInbox(platform: SocialPlatformOption, statusFilter: String) async throws -> [InboxMessageItem] { [] }

    func replyInbox(itemID: String, replyAll: Bool, platform: SocialPlatformOption, customReplyText: String, autoSend: Bool) async throws -> ReplyInboxResult {
        ReplyInboxResult(ok: true, processedCount: 0, errors: [])
    }
}
