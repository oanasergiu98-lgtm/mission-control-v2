import Foundation
import SwiftUI

extension Color {
    static let gemDarkBg = Color(red: 19 / 255, green: 19 / 255, blue: 20 / 255)        // #131314
    static let gemDarkSurface = Color(red: 30 / 255, green: 31 / 255, blue: 32 / 255)   // #1E1F20
    static let gemDarkHover = Color(red: 43 / 255, green: 44 / 255, blue: 46 / 255)     // #2B2C2E
    static let gemUserDark = Color(red: 40 / 255, green: 42 / 255, blue: 44 / 255)      // #282A2C
    static let gemLightSurface = Color(red: 240 / 255, green: 244 / 255, blue: 249 / 255) // #F0F4F9
    static let gemUserLight = Color(red: 231 / 255, green: 240 / 255, blue: 254 / 255)  // #E7F0FE

    static let gemGradient = LinearGradient(
        colors: [
            Color(red: 66 / 255, green: 133 / 255, blue: 244 / 255),
            Color(red: 155 / 255, green: 114 / 255, blue: 203 / 255),
            Color(red: 217 / 255, green: 101 / 255, blue: 112 / 255),
        ],
        startPoint: .leading,
        endPoint: .trailing
    )
}

enum ExecutionModeOption: String, CaseIterable, Identifiable, Sendable {
    case directGemini = "direct_gemini"
    case directGrok = "direct_grok"
    case geminiToGrok = "gemini_to_grok"

    var id: String { rawValue }
    var shortTitle: String {
        switch self {
        case .directGemini: return "Gemini"
        case .directGrok: return "Grok"
        case .geminiToGrok: return "Gemini → Grok"
        }
    }
}

struct DomainGem: Identifiable, Codable, Sendable, Equatable {
    var domainID: String
    var name: String
    var icon: String
    var description: String
    var systemPrompt: String
    var suggestions: [String]
    var id: String { domainID }

    enum CodingKeys: String, CodingKey {
        case domainID = "domain_id", name, icon, description
        case systemPrompt = "system_prompt", suggestions
    }

    static let defaults: [DomainGem] = [
        DomainGem(
            domainID: "social",
            name: "Social Media & Content",
            icon: "📣",
            description: "Instagram, TikTok, Fanvue, Inbox & copywriting viral",
            systemPrompt: "Ești strategist senior de Social Media (Instagram, TikTok, Fanvue).",
            suggestions: [
                "Scrie 5 hook-uri virale pentru un Reel nou",
                "Creează un caption + hashtag-uri pentru Instagram",
                "Redactează 3 răspunsuri calde pentru DM-uri VIP",
                "Propune un calendar de postări pe 7 zile",
            ]
        ),
        DomainGem(
            domainID: "media",
            name: "Media Studio & ComfyUI",
            icon: "🎨",
            description: "Prompturi foto/video, LoRA, Chroma, SDXL, Reels 9:16",
            systemPrompt: "Ești director de imagine și expert în prompturi ComfyUI.",
            suggestions: [
                "Compune un prompt foto golden hour pentru Chroma + LoRA",
                "Creează un storyboard pentru un Reel 9:16 de 5 secunde",
                "Optimizează lighting & camera settings pentru portret",
                "Generează o listă de negative prompts curate",
            ]
        ),
        DomainGem(
            domainID: "pc_dev",
            name: "PC Control & Programare",
            icon: "💻",
            description: "RTX, ComfyUI, Python/Swift, automatizări Windows",
            systemPrompt: "Ești Senior Systems & Software Engineer pe Windows.",
            suggestions: [
                "Scrie un script PowerShell pentru monitorizarea VRAM RTX",
                "Verifică arhitectura modulară a unui modul Python",
                "Explică cum să eliberez memorie în ComfyUI",
                "Propune un checklist de securitate pentru server gRPC",
            ]
        ),
    ]
}

struct ChatConversation: Identifiable, Codable, Sendable, Equatable {
    var conversationID: String
    var domainID: String
    var title: String
    var group: String?
    var updatedAtMs: Int64?
    var id: String { conversationID }

    enum CodingKeys: String, CodingKey {
        case conversationID = "conversation_id", domainID = "domain_id"
        case title, group, updatedAtMs = "updated_at_ms"
    }
}

struct ChatMessageItem: Identifiable, Codable, Sendable, Equatable {
    var id: String
    var role: String
    var content: String
    var mode: String
    var providerLabel: String
    var modelUsed: String
    var optimizedPrompt: String
    var statusNote: String?
    var errorMessage: String?

    enum CodingKeys: String, CodingKey {
        case id = "message_id", role, content, mode
        case providerLabel = "provider_label", modelUsed = "model_used"
        case optimizedPrompt = "optimized_prompt"
    }

    init(
        id: String = UUID().uuidString, role: String, content: String, mode: String = "",
        providerLabel: String = "", modelUsed: String = "", optimizedPrompt: String = "",
        statusNote: String? = nil, errorMessage: String? = nil
    ) {
        self.id = id; self.role = role; self.content = content; self.mode = mode
        self.providerLabel = providerLabel; self.modelUsed = modelUsed
        self.optimizedPrompt = optimizedPrompt; self.statusNote = statusNote
        self.errorMessage = errorMessage
    }
}

struct WebSettingsData: Codable, Sendable {
    var geminiKeySet: Bool
    var xaiKeySet: Bool
    var geminiModel: String
    var geminiSttModel: String
    var xaiModel: String
    var xaiBaseUrl: String

    enum CodingKeys: String, CodingKey {
        case geminiKeySet = "gemini_key_set", xaiKeySet = "xai_key_set"
        case geminiModel = "gemini_model", geminiSttModel = "gemini_stt_model"
        case xaiModel = "xai_model", xaiBaseUrl = "xai_base_url"
    }
}

struct SSEChatEvent: Sendable {
    var type: String
    var text: String
    var message: String
    var model: String
    var providerLabel: String
    var fullText: String
    var conversation: ChatConversation?
}
