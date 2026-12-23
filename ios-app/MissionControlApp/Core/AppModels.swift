import Foundation

struct ConnectionConfig: Equatable, Sendable {
    var host: String = "100.64.0.1"
    var port: Int = 50051
    var useTLS: Bool = false
    var authToken: String = ""
}

enum TaskStatusOption: Int, Sendable {
    case unspecified = 0, pending = 1, queued = 2, running = 3
    case awaitingApproval = 4, done = 5, error = 6, cancelled = 7

    var label: String {
        switch self {
        case .pending: return "PENDING"
        case .queued: return "QUEUED"
        case .running: return "RUNNING"
        case .awaitingApproval: return "APPROVAL"
        case .done: return "DONE"
        case .error: return "ERROR"
        case .cancelled: return "CANCELLED"
        case .unspecified: return "INFO"
        }
    }
}

enum AIProviderOption: Int, CaseIterable, Identifiable, Sendable {
    case auto = 0, gemini = 1, grok = 2
    var id: Int { rawValue }
    var title: String {
        switch self {
        case .auto: return "Auto"
        case .gemini: return "Gemini"
        case .grok: return "Grok"
        }
    }
}

enum TaskRouteOption: Int, CaseIterable, Identifiable, Sendable {
    case auto = 0, architecture = 1, social = 2, media = 3
    case pcControl = 4, inbox = 5, council = 6
    var id: Int { rawValue }
    var title: String {
        switch self {
        case .auto: return "Auto"
        case .architecture: return "Architecture"
        case .social: return "Social"
        case .media: return "Media GPU"
        case .pcControl: return "PC Control"
        case .inbox: return "Inbox"
        case .council: return "Council"
        }
    }
}

enum SocialPlatformOption: Int, Sendable {
    case unspecified = 0, instagram = 1, tiktok = 2, fanvue = 3, all = 4
    var title: String {
        switch self {
        case .instagram: return "Instagram"
        case .tiktok: return "TikTok"
        case .fanvue: return "Fanvue"
        case .all: return "All"
        case .unspecified: return "General"
        }
    }
}

enum ApprovalDecisionOption: Int, Sendable {
    case approve = 1, editAndApprove = 2, reject = 3
}

enum PCActionOption: Int, Sendable {
    case lockScreen = 1, comfyStart = 2, comfyInterrupt = 3, comfyFreeVRAM = 4
    case keyPress = 5, click = 6, typeText = 7, runShell = 8
}

struct ServerHealth: Sendable {
    var ok: Bool
    var serverVersion: String
    var redisConnected: Bool
    var sqliteConnected: Bool
    var activeGeminiModel: String
    var activeGrokModel: String
}

struct CommandReceipt: Sendable {
    var taskID: String
    var status: TaskStatusOption
    var message: String
}

struct LogEntry: Identifiable, Sendable {
    var id: String
    var taskID: String
    var status: TaskStatusOption
    var source: String
    var message: String
    var timestamp: Date
}

struct GpuData: Sendable {
    var available: Bool
    var name: String
    var utilizationPct: Int
    var vramUsedMB: Int
    var vramTotalMB: Int
    var temperatureC: Int
}

struct ComfyData: Sendable {
    var online: Bool
    var runningCount: Int
    var pendingCount: Int
    var url: String
}

struct TelemetryData: Sendable {
    var hostname: String
    var ramUsedGB: Double
    var ramTotalGB: Double
    var ramPercent: Int
    var diskFreeGB: Double
    var diskTotalGB: Double
    var gpu: GpuData
    var comfyUI: ComfyData
    var lanIP: String
    var tailscaleIP: String
    var redisQueueDepth: Int
    var timestamp: Date
}

struct ApprovalCard: Identifiable, Sendable {
    var id: String
    var taskID: String
    var kind: String
    var platform: SocialPlatformOption
    var summary: String
    var payloadJSON: String
    var status: Int
    var createdAt: Date
}

struct SocialPostItem: Identifiable, Sendable {
    var id: String
    var platform: SocialPlatformOption
    var postType: String
    var caption: String
    var status: String
    var remoteID: String
}

struct InboxMessageItem: Identifiable, Sendable {
    var id: String
    var platform: SocialPlatformOption
    var itemType: String
    var senderName: String
    var incomingText: String
    var draftReply: String
    var status: String
}

struct TranscribeResult: Sendable {
    var ok: Bool
    var text: String
    var dispatchedTaskID: String
    var error: String
}

struct PCActionResult: Sendable {
    var ok: Bool
    var output: String
    var error: String
    var approvalID: String
}

struct SyncInboxResult: Sendable {
    var fetchedCount: Int
    var newCount: Int
    var errors: [String]
}

struct ReplyInboxResult: Sendable {
    var ok: Bool
    var processedCount: Int
    var errors: [String]
}

enum ControlClientMessage: Sendable {
    case ping
    case command(text: String, route: TaskRouteOption, provider: AIProviderOption)
    case cancel(taskID: String)
}

enum ControlServerMessage: Sendable {
    case pong(ServerHealth)
    case ack(CommandReceipt)
    case event(LogEntry)
    case approvalUpdate(ApprovalCard)
}
