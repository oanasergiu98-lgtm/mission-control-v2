import Foundation
#if canImport(GRPC) && canImport(SwiftProtobuf)
import GRPC
import NIOCore
import SwiftProtobuf

/// Live gRPC-Swift 1.x transport implementing all 16 MissionControl RPCs over Tailscale/TLS.
actor GRPCMissionControlTransport: MissionControlTransport {
    private var config: ConnectionConfig
    private var group: (any EventLoopGroup)?
    private var channel: GRPCChannel?
    private var client: MCMissionControlAsyncClient?

    init(config: ConnectionConfig = ConnectionConfig()) {
        self.config = config
    }

    func updateConfig(_ config: ConnectionConfig) async {
        self.config = config
        try? await channel?.close().get()
        channel = nil
        client = nil
    }

    private func makeCallOptions() -> CallOptions {
        var opts = CallOptions()
        let token = config.authToken.trimmingCharacters(in: .whitespacesAndNewlines)
        if !token.isEmpty {
            opts.customMetadata.add(name: "authorization", value: "Bearer \(token)")
        }
        return opts
    }

    private func ensureClient() throws -> MCMissionControlAsyncClient {
        if let existing = client { return existing }
        let elg = group ?? PlatformSupport.makeEventLoopGroup(loopCount: 1)
        group = elg
        let security: GRPCChannelPool.Configuration.TransportSecurity = config.useTLS
            ? .tls(.makeClientDefault(compatibleWith: elg))
            : .plaintext
        let conn = try GRPCChannelPool.with(
            target: .host(config.host, port: config.port),
            transportSecurity: security,
            eventLoopGroup: elg
        )
        let stub = MCMissionControlAsyncClient(channel: conn, defaultCallOptions: makeCallOptions())
        channel = conn
        client = stub
        return stub
    }

    func ping() async throws -> ServerHealth {
        var req = MCPingRequest()
        req.clientID = "ios-swiftui"
        req.clientTimestampMs = Int64(Date().timeIntervalSince1970 * 1000)
        return GRPCMapping.health(try await ensureClient().ping(req, callOptions: makeCallOptions()))
    }

    func sendCommand(
        text: String, sessionID: String, route: TaskRouteOption,
        provider: AIProviderOption, requireApproval: Bool
    ) async throws -> CommandReceipt {
        var req = MCCommandRequest()
        req.sessionID = sessionID; req.text = text
        req.route = MCTaskRoute(rawValue: route.rawValue) ?? MCTaskRoute()
        req.provider = MCAIProvider(rawValue: provider.rawValue) ?? MCAIProvider()
        req.requireApproval = requireApproval
        let ack = try await ensureClient().sendCommand(req, callOptions: makeCallOptions())
        return CommandReceipt(taskID: ack.taskID, status: TaskStatusOption(rawValue: ack.status.rawValue) ?? .queued, message: ack.message)
    }

    func cancelTask(taskID: String) async throws -> CommandReceipt {
        var req = MCCancelTaskRequest(); req.taskID = taskID
        let ack = try await ensureClient().cancelTask(req, callOptions: makeCallOptions())
        return CommandReceipt(taskID: ack.taskID, status: TaskStatusOption(rawValue: ack.status.rawValue) ?? .cancelled, message: ack.message)
    }

    nonisolated func streamEvents(taskID: String, sessionID: String) -> AsyncThrowingStream<LogEntry, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let stub = try await self.ensureClient()
                    let opts = await self.makeCallOptions()
                    var req = MCStreamEventsRequest()
                    req.taskID = taskID; req.sessionID = sessionID
                    for try await evt in stub.streamEvents(req, callOptions: opts) {
                        continuation.yield(GRPCMapping.event(evt))
                    }
                    continuation.finish()
                } catch { continuation.finish(throwing: error) }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    nonisolated func openControlChannel(outgoing: AsyncStream<ControlClientMessage>) -> AsyncThrowingStream<ControlServerMessage, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let stub = try await self.ensureClient()
                    let opts = await self.makeCallOptions()
                    let bidi = stub.makeControlChannelCall(callOptions: opts)
                    let writer = Task {
                        for await msg in outgoing {
                            var frame = MCClientFrame()
                            switch msg {
                            case .ping: frame.ping = MCPingRequest()
                            case let .command(text, route, provider):
                                var cmd = MCCommandRequest()
                                cmd.text = text
                                cmd.route = MCTaskRoute(rawValue: route.rawValue) ?? MCTaskRoute()
                                cmd.provider = MCAIProvider(rawValue: provider.rawValue) ?? MCAIProvider()
                                frame.command = cmd
                            case let .cancel(taskID):
                                var c = MCCancelTaskRequest(); c.taskID = taskID
                                frame.cancel = c
                            }
                            try? await bidi.requestStream.send(frame)
                        }
                        bidi.requestStream.finish()
                    }
                    for try await frame in bidi.responseStream {
                        switch frame.payload {
                        case let .pong(p): continuation.yield(.pong(GRPCMapping.health(p)))
                        case let .ack(a): continuation.yield(.ack(CommandReceipt(taskID: a.taskID, status: TaskStatusOption(rawValue: a.status.rawValue) ?? .queued, message: a.message)))
                        case let .event(e): continuation.yield(.event(GRPCMapping.event(e)))
                        case let .approvalUpdate(ap): continuation.yield(.approvalUpdate(GRPCMapping.approval(ap)))
                        default: break
                        }
                    }
                    writer.cancel()
                    continuation.finish()
                } catch { continuation.finish(throwing: error) }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    func getTelemetry() async throws -> TelemetryData {
        GRPCMapping.telemetry(try await ensureClient().getTelemetry(MCTelemetryRequest(), callOptions: makeCallOptions()))
    }

    nonisolated func streamTelemetry(intervalMS: UInt32) -> AsyncThrowingStream<TelemetryData, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let stub = try await self.ensureClient()
                    let opts = await self.makeCallOptions()
                    var req = MCTelemetryStreamRequest(); req.intervalMs = intervalMS
                    for try await snap in stub.streamTelemetry(req, callOptions: opts) {
                        continuation.yield(GRPCMapping.telemetry(snap))
                    }
                    continuation.finish()
                } catch { continuation.finish(throwing: error) }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    func captureScreenshot(maxWidth: UInt32, jpegQuality: UInt32) async throws -> Data {
        var req = MCScreenshotRequest(); req.maxWidth = maxWidth; req.jpegQuality = jpegQuality
        var buffer = Data()
        for try await chunk in try ensureClient().captureScreenshot(req, callOptions: makeCallOptions()) {
            buffer.append(chunk.data)
            if chunk.isLast { break }
        }
        return buffer
    }

    func executePCAction(_ action: PCActionOption, argument: String, x: Int32, y: Int32) async throws -> PCActionResult {
        var req = MCPCActionRequest()
        req.action = MCPCActionType(rawValue: action.rawValue) ?? MCPCActionType()
        req.argument = argument; req.x = x; req.y = y
        let resp = try await ensureClient().executePCAction(req, callOptions: makeCallOptions())
        return PCActionResult(ok: resp.ok, output: resp.output, error: resp.error, approvalID: resp.approvalID)
    }

    func transcribeAudio(data: Data, mimeType: String, languageHint: String, autoDispatch: Bool, sessionID: String) async throws -> TranscribeResult {
        let call = try ensureClient().makeTranscribeAudioCall(callOptions: makeCallOptions())
        var offset = 0
        while offset < data.count {
            let end = min(offset + 32768, data.count)
            var chunk = MCAudioChunk()
            chunk.data = data.subdata(in: offset..<end)
            chunk.mimeType = mimeType; chunk.languageHint = languageHint
            chunk.autoDispatch = autoDispatch && (end == data.count); chunk.sessionID = sessionID
            try await call.requestStream.send(chunk)
            offset = end
        }
        call.requestStream.finish()
        let resp = try await call.response
        return TranscribeResult(ok: resp.ok, text: resp.text, dispatchedTaskID: resp.dispatchedTaskID, error: resp.error)
    }

    func listApprovals(statusFilter: Int) async throws -> [ApprovalCard] {
        var req = MCListApprovalsRequest()
        req.statusFilter = MCApprovalStatus(rawValue: statusFilter) ?? MCApprovalStatus()
        let resp = try await ensureClient().listApprovals(req, callOptions: makeCallOptions())
        return resp.items.map(GRPCMapping.approval)
    }

    func resolveApproval(approvalID: String, decision: ApprovalDecisionOption, editedPayloadJSON: String, note: String) async throws -> ApprovalCard {
        var req = MCResolveApprovalRequest()
        req.approvalID = approvalID
        req.decision = MCApprovalDecision(rawValue: decision.rawValue) ?? MCApprovalDecision()
        req.editedPayloadJson = editedPayloadJSON; req.note = note
        return GRPCMapping.approval(try await ensureClient().resolveApproval(req, callOptions: makeCallOptions()))
    }

    func listPosts(platform: SocialPlatformOption) async throws -> [SocialPostItem] {
        var req = MCListPostsRequest(); req.platform = MCSocialPlatform(rawValue: platform.rawValue) ?? MCSocialPlatform()
        let resp = try await ensureClient().listPosts(req, callOptions: makeCallOptions())
        return resp.posts.map {
            SocialPostItem(id: $0.postID, platform: SocialPlatformOption(rawValue: $0.platform.rawValue) ?? .unspecified, postType: $0.postType, caption: $0.caption, status: $0.status, remoteID: $0.remoteID)
        }
    }

    func syncInbox(platform: SocialPlatformOption) async throws -> SyncInboxResult {
        var req = MCSyncInboxRequest(); req.platform = MCSocialPlatform(rawValue: platform.rawValue) ?? MCSocialPlatform()
        let resp = try await ensureClient().syncInbox(req, callOptions: makeCallOptions())
        return SyncInboxResult(fetchedCount: Int(resp.fetchedCount), newCount: Int(resp.newCount), errors: resp.errors)
    }

    func listInbox(platform: SocialPlatformOption, statusFilter: String) async throws -> [InboxMessageItem] {
        var req = MCListInboxRequest()
        req.platform = MCSocialPlatform(rawValue: platform.rawValue) ?? MCSocialPlatform(); req.statusFilter = statusFilter
        let resp = try await ensureClient().listInbox(req, callOptions: makeCallOptions())
        return resp.items.map {
            InboxMessageItem(id: $0.itemID, platform: SocialPlatformOption(rawValue: $0.platform.rawValue) ?? .unspecified, itemType: $0.itemType, senderName: $0.senderName, incomingText: $0.incomingText, draftReply: $0.draftReply, status: $0.status)
        }
    }

    func replyInbox(itemID: String, replyAll: Bool, platform: SocialPlatformOption, customReplyText: String, autoSend: Bool) async throws -> ReplyInboxResult {
        var req = MCReplyInboxRequest()
        req.itemID = itemID; req.replyAll = replyAll
        req.platform = MCSocialPlatform(rawValue: platform.rawValue) ?? MCSocialPlatform()
        req.customReplyText = customReplyText; req.autoSend = autoSend
        let resp = try await ensureClient().replyInbox(req, callOptions: makeCallOptions())
        return ReplyInboxResult(ok: resp.ok, processedCount: Int(resp.processedCount), errors: resp.errors)
    }
}
#else
/// Fallback alias used before grpc-swift & generated proto stubs are added in Xcode.
typealias GRPCMissionControlTransport = PreviewMockTransport
#endif
