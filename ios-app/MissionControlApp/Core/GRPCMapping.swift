import Foundation
#if canImport(GRPC) && canImport(SwiftProtobuf)
import GRPC
import SwiftProtobuf

/// Maps generated Protobuf messages to Mission Control Swift app models.
enum GRPCMapping {
    static func event(_ e: MCMissionEvent) -> LogEntry {
        LogEntry(
            id: e.eventID.isEmpty ? UUID().uuidString : e.eventID,
            taskID: e.taskID,
            status: TaskStatusOption(rawValue: e.status.rawValue) ?? .unspecified,
            source: e.source,
            message: e.message,
            timestamp: Date(timeIntervalSince1970: Double(e.timestampMs) / 1000)
        )
    }

    static func approval(_ a: MCApprovalItem) -> ApprovalCard {
        ApprovalCard(
            id: a.approvalID,
            taskID: a.taskID,
            kind: a.kind,
            platform: SocialPlatformOption(rawValue: a.platform.rawValue) ?? .unspecified,
            summary: a.summary,
            payloadJSON: a.payloadJson,
            status: a.status.rawValue,
            createdAt: Date(timeIntervalSince1970: Double(a.createdAtMs) / 1000)
        )
    }

    static func health(_ p: MCPingResponse) -> ServerHealth {
        ServerHealth(
            ok: p.ok,
            serverVersion: p.serverVersion,
            redisConnected: p.redisConnected,
            sqliteConnected: p.sqliteConnected,
            activeGeminiModel: p.activeGeminiModel,
            activeGrokModel: p.activeGrokModel
        )
    }

    static func telemetry(_ t: MCTelemetrySnapshot) -> TelemetryData {
        TelemetryData(
            hostname: t.hostname,
            ramUsedGB: t.ramUsedGb,
            ramTotalGB: t.ramTotalGb,
            ramPercent: Int(t.ramPercent),
            diskFreeGB: t.diskFreeGb,
            diskTotalGB: t.diskTotalGb,
            gpu: GpuData(
                available: t.gpu.available,
                name: t.gpu.name,
                utilizationPct: Int(t.gpu.utilizationPct),
                vramUsedMB: Int(t.gpu.vramUsedMb),
                vramTotalMB: Int(t.gpu.vramTotalMb),
                temperatureC: Int(t.gpu.temperatureC)
            ),
            comfyUI: ComfyData(
                online: t.comfyui.online,
                runningCount: Int(t.comfyui.runningCount),
                pendingCount: Int(t.comfyui.pendingCount),
                url: t.comfyui.url
            ),
            lanIP: t.lanIp,
            tailscaleIP: t.tailscaleIp,
            redisQueueDepth: Int(t.redisQueueDepth),
            timestamp: Date(timeIntervalSince1970: Double(t.timestampMs) / 1000)
        )
    }
}
#endif
