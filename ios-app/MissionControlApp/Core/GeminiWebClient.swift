import Foundation

/// HTTP/SSE client talking to Mission Control's FastAPI Web API (:8080) over Tailscale.
actor GeminiWebClient {
    private var baseURL = "http://100.119.182.46:8080"
    private var token = ""

    func configure(host: String, port: Int, useTLS: Bool, token: String) {
        let cleanHost = host.trimmingCharacters(in: .whitespacesAndNewlines)
        let scheme = useTLS ? "https" : "http"
        self.baseURL = "\(scheme)://\(cleanHost):\(port)"
        self.token = token.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func makeRequest(path: String, method: String = "GET", body: Data? = nil) throws -> URLRequest {
        guard let url = URL(string: "\(baseURL)\(path)") else {
            throw URLError(.badURL)
        }
        var req = URLRequest(url: url, timeoutInterval: 25)
        req.httpMethod = method
        if !token.isEmpty {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        if let body {
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return req
    }

    private func sendJSON<T: Decodable>(_ path: String, method: String = "GET", body: [String: Any]? = nil) async throws -> T {
        let data = try body.map { try JSONSerialization.data(withJSONObject: $0) }
        let req = try makeRequest(path: path, method: method, body: data)
        let (respData, resp) = try await URLSession.shared.data(for: req)
        if let http = resp as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
            let text = String(data: respData, encoding: .utf8) ?? "HTTP \(http.statusCode)"
            throw NSError(domain: "GeminiWebClient", code: http.statusCode, userInfo: [NSLocalizedDescriptionKey: text])
        }
        return try JSONDecoder().decode(T.self, from: respData)
    }

    func fetchDomains() async throws -> [DomainGem] {
        struct Wrapper: Decodable { let domains: [DomainGem] }
        let res: Wrapper = try await sendJSON("/api/domains")
        return res.domains
    }

    func updateDomainPrompt(domainID: String, systemPrompt: String) async throws -> DomainGem {
        struct Wrapper: Decodable { let domain: DomainGem }
        let res: Wrapper = try await sendJSON("/api/domains/\(domainID)", method: "PUT", body: ["system_prompt": systemPrompt])
        return res.domain
    }

    func fetchConversations() async throws -> [ChatConversation] {
        struct Wrapper: Decodable { let conversations: [ChatConversation] }
        let res: Wrapper = try await sendJSON("/api/conversations")
        return res.conversations
    }

    func renameConversation(id: String, title: String) async throws -> ChatConversation {
        struct Wrapper: Decodable { let conversation: ChatConversation }
        let res: Wrapper = try await sendJSON("/api/conversations/\(id)", method: "PATCH", body: ["title": title])
        return res.conversation
    }

    func deleteConversation(id: String) async throws {
        struct OkResp: Decodable { let ok: Bool }
        let _: OkResp = try await sendJSON("/api/conversations/\(id)", method: "DELETE")
    }

    func fetchMessages(conversationID: String) async throws -> [ChatMessageItem] {
        struct Wrapper: Decodable { let messages: [ChatMessageItem] }
        let res: Wrapper = try await sendJSON("/api/conversations/\(conversationID)/messages")
        return res.messages
    }

    func fetchSettings() async throws -> WebSettingsData {
        try await sendJSON("/api/settings")
    }

    func saveSettings(geminiKey: String, geminiModel: String, xaiKey: String, xaiModel: String) async throws -> WebSettingsData {
        try await sendJSON("/api/settings", method: "PUT", body: [
            "gemini_api_key": geminiKey,
            "gemini_model": geminiModel,
            "xai_api_key": xaiKey,
            "xai_model": xaiModel,
        ])
    }

    nonisolated func streamChat(
        conversationID: String, domainID: String, mode: ExecutionModeOption, prompt: String
    ) -> AsyncThrowingStream<SSEChatEvent, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let payload: [String: Any] = [
                        "conversation_id": conversationID,
                        "domain_id": domainID,
                        "mode": mode.rawValue,
                        "prompt": prompt,
                        "attachments": [],
                    ]
                    let body = try JSONSerialization.data(withJSONObject: payload)
                    var req = try await self.makeRequest(path: "/api/chat/stream", method: "POST", body: body)
                    req.timeoutInterval = 180
                    let (bytes, resp) = try await URLSession.shared.bytes(for: req)
                    if let http = resp as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                        throw NSError(domain: "GeminiSSE", code: http.statusCode, userInfo: [NSLocalizedDescriptionKey: "HTTP \(http.statusCode)"])
                    }
                    for try await line in bytes.lines {
                        let trimmed = line.trimmingCharacters(in: .whitespaces)
                        guard trimmed.hasPrefix("data:") else { continue }
                        let raw = trimmed.dropFirst(5).trimmingCharacters(in: .whitespaces)
                        guard let data = raw.data(using: .utf8),
                              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
                        var conv: ChatConversation?
                        if let cDict = obj["conversation"] as? [String: Any],
                           let cData = try? JSONSerialization.data(withJSONObject: cDict) {
                            conv = try? JSONDecoder().decode(ChatConversation.self, from: cData)
                        }
                        continuation.yield(SSEChatEvent(
                            type: obj["type"] as? String ?? "",
                            text: obj["text"] as? String ?? "",
                            message: obj["message"] as? String ?? "",
                            model: obj["model"] as? String ?? "",
                            providerLabel: obj["provider_label"] as? String ?? "",
                            fullText: obj["full_text"] as? String ?? "",
                            conversation: conv
                        ))
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
