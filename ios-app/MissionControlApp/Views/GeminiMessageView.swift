import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

struct GeminiMessageView: View {
    let message: ChatMessageItem
    let isDark: Bool
    @State private var showOptimized = false
    @State private var copiedBlockIndex: Int?

    var body: some View {
        if message.role == "user" {
            HStack {
                Spacer(minLength: 48)
                Text(message.content)
                    .font(.body)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                    .background(isDark ? Color.gemUserDark : Color.gemUserLight, in: RoundedRectangle(cornerRadius: 22))
                    .textSelection(.enabled)
            }
        } else {
            HStack(alignment: .top, spacing: 10) {
                Circle()
                    .fill(Color.gemGradient)
                    .frame(width: 28, height: 28)
                    .overlay(Text("✦").font(.caption.bold()).foregroundStyle(.white))
                    .padding(.top, 2)

                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 6) {
                        Text(badgeTitle)
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(badgeColor)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(badgeColor.opacity(0.16), in: Capsule())
                        if !message.modelUsed.isEmpty {
                            Text(message.modelUsed)
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                    }

                    if let status = message.statusNote, !status.isEmpty {
                        HStack(spacing: 6) {
                            ProgressView().controlSize(.mini)
                            Text(status).font(.caption).foregroundStyle(.secondary)
                        }
                    }

                    if !message.optimizedPrompt.isEmpty {
                        DisclosureGroup(isExpanded: $showOptimized) {
                            Text(message.optimizedPrompt)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .textSelection(.enabled)
                                .padding(.top, 6)
                        } label: {
                            Text("Prompt optimizat de Gemini (click pentru a vedea)")
                                .font(.caption.weight(.medium))
                                .foregroundStyle(Color.purple)
                        }
                        .padding(12)
                        .background(isDark ? Color.gemDarkSurface : Color.gemLightSurface, in: RoundedRectangle(cornerRadius: 14))
                    }

                    if !message.content.isEmpty {
                        formattedContent(message.content)
                    }

                    if let err = message.errorMessage, !err.isEmpty {
                        Text(err)
                            .font(.caption)
                            .foregroundStyle(.red)
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(Color.red.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
                    }
                }
                Spacer(minLength: 8)
            }
        }
    }

    private var badgeTitle: String {
        if !message.providerLabel.isEmpty { return message.providerLabel }
        if message.mode == "gemini_to_grok" { return "Gemini → Grok" }
        if message.mode == "direct_grok" { return "Grok" }
        return "Gemini"
    }

    private var badgeColor: Color {
        if badgeTitle.contains("→") { return .purple }
        if badgeTitle.lowercased().contains("grok") { return .green }
        return .blue
    }

    @ViewBuilder
    private func formattedContent(_ text: String) -> some View {
        let blocks = splitCodeBlocks(text)
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(blocks.enumerated()), id: \.offset) { idx, block in
                if block.isCode {
                    VStack(alignment: .leading, spacing: 0) {
                        HStack {
                            Text(block.lang.isEmpty ? "code" : block.lang)
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                            Spacer()
                            Button {
                                #if canImport(UIKit)
                                UIPasteboard.general.string = block.content
                                #endif
                                copiedBlockIndex = idx
                                Task {
                                    try? await Task.sleep(for: .seconds(1.5))
                                    if copiedBlockIndex == idx { copiedBlockIndex = nil }
                                }
                            } label: {
                                Text(copiedBlockIndex == idx ? "Copiat!" : "Copy")
                                    .font(.caption2.bold())
                                    .foregroundStyle(.white.opacity(0.9))
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 3)
                                    .background(Color.white.opacity(0.14), in: Capsule())
                            }
                        }
                        .padding(.horizontal, 12)
                        .padding(.vertical, 7)
                        .background(Color(red: 22 / 255, green: 27 / 255, blue: 34 / 255))

                        ScrollView(.horizontal, showsIndicators: false) {
                            Text(block.content)
                                .font(.system(.caption, design: .monospaced))
                                .foregroundStyle(.white)
                                .textSelection(.enabled)
                                .padding(12)
                        }
                        .background(Color(red: 13 / 255, green: 17 / 255, blue: 23 / 255))
                    }
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                } else if let attr = try? AttributedString(markdown: block.content, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)) {
                    Text(attr)
                        .font(.body)
                        .textSelection(.enabled)
                } else {
                    Text(block.content)
                        .font(.body)
                        .textSelection(.enabled)
                }
            }
        }
    }

    private struct TextBlock {
        let isCode: Bool
        let lang: String
        let content: String
    }

    private func splitCodeBlocks(_ text: String) -> [TextBlock] {
        var result: [TextBlock] = []
        let lines = text.components(separatedBy: "\n")
        var inCode = false
        var lang = ""
        var buffer: [String] = []

        for line in lines {
            if line.trimmingCharacters(in: .whitespaces).hasPrefix("```") {
                if inCode {
                    result.append(TextBlock(isCode: true, lang: lang, content: buffer.joined(separator: "\n")))
                    buffer = []; lang = ""; inCode = false
                } else {
                    if !buffer.isEmpty {
                        result.append(TextBlock(isCode: false, lang: "", content: buffer.joined(separator: "\n")))
                        buffer = []
                    }
                    lang = line.trimmingCharacters(in: .whitespaces).dropFirst(3).trimmingCharacters(in: .whitespaces)
                    inCode = true
                }
            } else {
                buffer.append(line)
            }
        }
        if !buffer.isEmpty {
            result.append(TextBlock(isCode: inCode, lang: lang, content: buffer.joined(separator: "\n")))
        }
        return result
    }
}
