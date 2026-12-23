function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

export function renderMarkdown(raw) {
  const html = window.marked ? window.marked.parse(raw || "", { breaks: true, gfm: true }) : escapeHtml(raw);
  const clean = window.DOMPurify ? window.DOMPurify.sanitize(html) : html;
  const tpl = document.createElement("div");
  tpl.innerHTML = clean;

  tpl.querySelectorAll("pre").forEach((pre) => {
    const code = pre.querySelector("code");
    const langMatch = (code?.className || "").match(/language-([\w-]+)/);
    const lang = langMatch ? langMatch[1] : "code";
    if (code && window.hljs) {
      try { window.hljs.highlightElement(code); } catch {}
    }
    const wrap = document.createElement("div");
    wrap.className = "code-wrap";
    wrap.innerHTML = `<div class="code-header"><span>${escapeHtml(lang)}</span><button class="copy-btn">Copy</button></div>`;
    pre.replaceWith(wrap);
    wrap.appendChild(pre);
  });
  return tpl.innerHTML;
}

export function bindCopyButtons(root) {
  root.querySelectorAll(".copy-btn").forEach((btn) => {
    if (btn.dataset.bound) return;
    btn.dataset.bound = "1";
    btn.addEventListener("click", async () => {
      const code = btn.closest(".code-wrap")?.querySelector("code")?.textContent || "";
      try {
        await navigator.clipboard.writeText(code);
        btn.textContent = "Copiat!";
        setTimeout(() => { btn.textContent = "Copy"; }, 1600);
      } catch {}
    });
  });
}

function badgeClass(label) {
  if (label.includes("→")) return "bg-purple-500/15 text-purple-600 dark:text-purple-300 border-purple-500/30";
  if (label.toLowerCase().includes("grok")) return "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30";
  return "bg-blue-500/15 text-blue-600 dark:text-blue-300 border-blue-500/30";
}

export function renderWelcome(container, domain, onPickSuggestion) {
  const suggestions = (domain?.suggestions || []).slice(0, 4);
  container.innerHTML = `
    <div class="pt-10 pb-6 px-2">
      <h1 class="text-4xl md:text-5xl font-semibold tracking-tight gem-gradient-text mb-2">Salut, Sergiu</h1>
      <p class="text-xl text-zinc-500 dark:text-zinc-400 mb-8">Cu ce începem în <span class="text-zinc-800 dark:text-zinc-200 font-medium">${escapeHtml(domain?.name || "Mission Control")}</span>?</p>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        ${suggestions.map((s) => `
          <button class="suggestion-card text-left p-4 rounded-2xl bg-[#F0F4F9] hover:bg-zinc-200/80 dark:bg-[#1E1F20] dark:hover:bg-[#2B2C2E] border border-zinc-200/70 dark:border-zinc-800 transition text-sm leading-relaxed">
            ${escapeHtml(s)}
          </button>
        `).join("")}
      </div>
    </div>`;
  container.querySelectorAll(".suggestion-card").forEach((btn, idx) => {
    btn.addEventListener("click", () => onPickSuggestion(suggestions[idx]));
  });
}

export function createMessageEl(msg) {
  const el = document.createElement("div");
  if (msg.role === "user") {
    const attHtml = (msg.attachments || []).map((a) =>
      `<span class="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full bg-black/10 dark:bg-white/10">📎 ${escapeHtml(a.filename || "fișier")}</span>`
    ).join(" ");
    el.className = "flex justify-end";
    el.innerHTML = `
      <div class="max-w-[82%] rounded-3xl px-5 py-3 bg-[#E7F0FE] dark:bg-[#282A2C] text-[15px] leading-relaxed whitespace-pre-wrap">
        ${attHtml ? `<div class="mb-1.5 flex flex-wrap gap-1">${attHtml}</div>` : ""}${escapeHtml(msg.content)}
      </div>`;
    return el;
  }

  const label = msg.provider_label || (msg.mode === "gemini_to_grok" ? "Gemini → Grok" : msg.mode === "direct_grok" ? "Grok" : "Gemini");
  el.className = "flex items-start gap-3";
  const optHtml = msg.optimized_prompt ? `
    <details class="accordion mb-3 rounded-2xl bg-[#F0F4F9] dark:bg-[#1E1F20] border border-zinc-200 dark:border-zinc-800 overflow-hidden">
      <summary class="flex items-center gap-2 px-4 py-2.5 text-xs font-medium text-purple-600 dark:text-purple-300">
        <span class="acc-arrow inline-block">▶</span>
        <span>Prompt optimizat de Gemini (click pentru a vedea)</span>
      </summary>
      <div class="opt-body px-4 pb-3 pt-1 text-xs text-zinc-600 dark:text-zinc-300 whitespace-pre-wrap border-t border-zinc-200 dark:border-zinc-800">${escapeHtml(msg.optimized_prompt)}</div>
    </details>` : "";

  el.innerHTML = `
    <div class="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-white text-xs font-bold shrink-0 mt-0.5">✦</div>
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 mb-1.5">
        <span class="provider-badge text-[11px] font-medium px-2 py-0.5 rounded-full border ${badgeClass(label)}">${escapeHtml(label)}</span>
        ${msg.model_used ? `<span class="text-[11px] text-zinc-500">${escapeHtml(msg.model_used)}</span>` : ""}
      </div>
      <div class="status-line hidden text-xs text-zinc-500 dark:text-zinc-400 mb-2 flex items-center gap-2"></div>
      <div class="opt-slot">${optHtml}</div>
      <div class="md-body">${msg.content ? renderMarkdown(msg.content) : ""}</div>
      <div class="error-slot hidden mt-2 rounded-xl border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-500 dark:text-red-300"></div>
    </div>`;
  bindCopyButtons(el);
  return el;
}

export function setBubbleOptimizedPrompt(el, text) {
  const slot = el.querySelector(".opt-slot");
  if (!slot) return;
  slot.innerHTML = `
    <details class="accordion mb-3 rounded-2xl bg-[#F0F4F9] dark:bg-[#1E1F20] border border-zinc-200 dark:border-zinc-800 overflow-hidden">
      <summary class="flex items-center gap-2 px-4 py-2.5 text-xs font-medium text-purple-600 dark:text-purple-300">
        <span class="acc-arrow inline-block">▶</span>
        <span>Prompt optimizat de Gemini (click pentru a vedea)</span>
      </summary>
      <div class="opt-body px-4 pb-3 pt-1 text-xs text-zinc-600 dark:text-zinc-300 whitespace-pre-wrap border-t border-zinc-200 dark:border-zinc-800">${escapeHtml(text)}</div>
    </details>`;
}
