import Foundation
import Observation

@MainActor
@Observable
final class ChatState {
    var webPort: Int
    var isDarkMode: Bool
    var domains: [DomainGem] = DomainGem.defaults
    var activeDomainID = "social"
    var conversations: [ChatConversation] = []
    var activeConversationID = ""
    var messages: [ChatMessageItem] = []
    var mode: ExecutionModeOption = .geminiToGrok
    var isStreaming = false
    var webSettings: WebSettingsData?
    var errorBanner: String?

    private let client = GeminiWebClient()

    var activeDomain: DomainGem {
        domains.first(where: { $0.domainID == activeDomainID }) ?? domains.first ?? DomainGem.defaults[0]
    }

    init() {
        let d = UserDefaults.standard
        let savedPort = d.integer(forKey: "mc_web_port")
        self.webPort = savedPort > 0 ? savedPort : 8080
        self.isDarkMode = d.object(forKey: "mc_dark_mode") == nil ? true : d.bool(forKey: "mc_dark_mode")
    }

    func toggleTheme() {
        isDarkMode.toggle()
        UserDefaults.standard.set(isDarkMode, forKey: "mc_dark_mode")
    }

    func configure(host: String, useTLS: Bool, token: String) async {
        UserDefaults.standard.set(webPort, forKey: "mc_web_port")
        await client.configure(host: host, port: webPort, useTLS: useTLS, token: token)
    }

    func bootstrap(host: String, useTLS: Bool, token: String) async {
        errorBanner = nil
        await configure(host: host, useTLS: useTLS, token: token)
        do {
            async let doms = client.fetchDomains()
            async let convs = client.fetchConversations()
            let (loadedDoms, loadedConvs) = try await (doms, convs)
            if !loadedDoms.isEmpty { domains = loadedDoms }
            conversations = loadedConvs
            if !domains.contains(where: { $0.domainID == activeDomainID }), let first = domains.first {
                activeDomainID = first.domainID
            }
        } catch {
            errorBanner = "Web API (:\(webPort)): \(error.localizedDescription)"
        }
    }

    func selectDomain(_ domain: DomainGem) {
        activeDomainID = domain.domainID
        activeConversationID = ""
        messages = []
    }

    func newChat() {
        activeConversationID = ""
        messages = []
    }

    func openConversation(_ conv: ChatConversation) async {
        activeConversationID = conv.conversationID
        activeDomainID = conv.domainID
        do {
            messages = try await client.fetchMessages(conversationID: conv.conversationID)
        } catch {
            errorBanner = error.localizedDescription
        }
    }

    func renameConversation(_ conv: ChatConversation, to newTitle: String) async {
        let clean = newTitle.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        do {
            let updated = try await client.renameConversation(id: conv.conversationID, title: clean)
            if let idx = conversations.firstIndex(where: { $0.conversationID == updated.conversationID }) {
                conversations[idx] = updated
            }
        } catch { errorBanner = error.localizedDescription }
    }

    func deleteConversation(_ conv: ChatConversation) async {
        do {
            try await client.deleteConversation(id: conv.conversationID)
            conversations.removeAll { $0.conversationID == conv.conversationID }
            if activeConversationID == conv.conversationID { newChat() }
        } catch { errorBanner = error.localizedDescription }
    }

    func sendMessage(_ rawText: String) async {
        let text = rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, !isStreaming else { return }
        errorBanner = nil

        messages.append(ChatMessageItem(role: "user", content: text, mode: mode.rawValue))
        let aiIndex = messages.count
        messages.append(ChatMessageItem(role: "assistant", content: "", mode: mode.rawValue, providerLabel: mode.shortTitle))
        isStreaming = true

        do {
            let stream = client.streamChat(
                conversationID: activeConversationID,
                domainID: activeDomainID,
                mode: mode,
                prompt: text
            )
            for try await evt in stream {
                switch evt.type {
                case "meta":
                    if let conv = evt.conversation {
                        activeConversationID = conv.conversationID
                        if let i = conversations.firstIndex(where: { $0.conversationID == conv.conversationID }) {
                            conversations[i] = conv
                        } else {
                            conversations.insert(conv, at: 0)
                        }
                    }
                case "status":
                    messages[aiIndex].statusNote = evt.message
                case "optimized_prompt":
                    messages[aiIndex].optimizedPrompt = evt.text
                case "delta":
                    messages[aiIndex].statusNote = nil
                    messages[aiIndex].content += evt.text
                case "done":
                    messages[aiIndex].statusNote = nil
                    if !evt.fullText.isEmpty { messages[aiIndex].content = evt.fullText }
                    messages[aiIndex].providerLabel = evt.providerLabel.isEmpty ? mode.shortTitle : evt.providerLabel
                    messages[aiIndex].modelUsed = evt.model
                case "error":
                    messages[aiIndex].statusNote = nil
                    messages[aiIndex].errorMessage = evt.message
                default:
                    break
                }
            }
        } catch {
            messages[aiIndex].statusNote = nil
            messages[aiIndex].errorMessage = "Eroare conexiune: \(error.localizedDescription)"
        }
        isStreaming = false
    }

    func loadSettings() async {
        do { webSettings = try await client.fetchSettings() }
        catch { errorBanner = error.localizedDescription }
    }

    func saveSettings(geminiKey: String, geminiModel: String, xaiKey: String, xaiModel: String) async throws {
        webSettings = try await client.saveSettings(
            geminiKey: geminiKey, geminiModel: geminiModel, xaiKey: xaiKey, xaiModel: xaiModel
        )
    }

    func updateDomainPrompt(domainID: String, prompt: String) async throws {
        let updated = try await client.updateDomainPrompt(domainID: domainID, systemPrompt: prompt)
        if let idx = domains.firstIndex(where: { $0.domainID == domainID }) {
            domains[idx] = updated
        }
    }
}
