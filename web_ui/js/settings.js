import { apiFetch } from "./api.js";

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

export async function openSettingsModal(modal, contentEl, domains, onSaved, onToggleTheme) {
  const cfg = await apiFetch("/api/settings");
  const isDark = document.documentElement.classList.contains("dark");

  contentEl.innerHTML = `
    <div class="flex items-center justify-between mb-5">
      <h2 class="text-lg font-semibold">Setări AI &amp; Domenii</h2>
      <button id="closeSettingsBtn" class="p-1.5 rounded-full hover:bg-zinc-200 dark:hover:bg-[#2B2C2E]">✕</button>
    </div>

    <div class="space-y-5 text-sm">
      <section class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-3">
        <div class="flex items-center justify-between">
          <h3 class="font-semibold">Aspect (Temă)</h3>
          <button id="modalThemeBtn" class="px-3 py-1 rounded-full bg-zinc-200 dark:bg-[#1E1F20] text-xs font-medium">${isDark ? "🌙 Dark Mode" : "☀️ Light Mode"}</button>
        </div>
      </section>

      <section class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-3">
        <h3 class="font-semibold">Modele &amp; Chei API (salvate în .env)</h3>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs text-zinc-500 mb-1">Gemini API Key ${cfg.gemini_key_set ? "✅" : "⚠️"}</label>
            <input id="setGemKey" type="password" placeholder="${cfg.gemini_key_set ? "Configurată (lasă gol pt. a păstra)" : "AIza..."}" class="w-full rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-300 dark:border-zinc-700 px-3 py-2 text-xs outline-none" />
          </div>
          <div>
            <label class="block text-xs text-zinc-500 mb-1">Model Gemini</label>
            <input id="setGemModel" type="text" value="${escapeHtml(cfg.gemini_model)}" placeholder="ex: gemini-2.5-flash" class="w-full rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-300 dark:border-zinc-700 px-3 py-2 text-xs outline-none" />
          </div>
          <div>
            <label class="block text-xs text-zinc-500 mb-1">xAI Grok API Key ${cfg.xai_key_set ? "✅" : "⚠️"}</label>
            <input id="setXaiKey" type="password" placeholder="${cfg.xai_key_set ? "Configurată (lasă gol pt. a păstra)" : "xai-..."}" class="w-full rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-300 dark:border-zinc-700 px-3 py-2 text-xs outline-none" />
          </div>
          <div>
            <label class="block text-xs text-zinc-500 mb-1">Model Grok</label>
            <input id="setXaiModel" type="text" value="${escapeHtml(cfg.xai_model)}" placeholder="ex: grok-3" class="w-full rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-300 dark:border-zinc-700 px-3 py-2 text-xs outline-none" />
          </div>
        </div>
        <div class="flex flex-wrap gap-1.5 pt-1 text-[11px]">
          <span class="text-zinc-500 self-center mr-1">Preset rapid:</span>
          <button data-fill="gem:gemini-2.5-pro" class="preset-btn px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-500">gemini-2.5-pro</button>
          <button data-fill="gem:gemini-2.5-flash" class="preset-btn px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-500">gemini-2.5-flash</button>
          <button data-fill="xai:grok-3" class="preset-btn px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-500">grok-3</button>
          <button data-fill="xai:grok-3-mini" class="preset-btn px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-500">grok-3-mini</button>
        </div>
        <button id="saveApiBtn" class="px-4 py-2 rounded-full bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium">Salvează modele &amp; chei</button>
        <span id="saveApiMsg" class="text-xs text-emerald-400 ml-2"></span>
      </section>

      <section class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-3">
        <h3 class="font-semibold">System Prompt per Domeniu</h3>
        ${domains.map((d) => `
          <div class="space-y-1.5 pt-2 border-t border-zinc-200 dark:border-zinc-800 first:border-0 first:pt-0">
            <div class="flex items-center justify-between">
              <span class="font-medium text-xs">${escapeHtml(d.icon)} ${escapeHtml(d.name)}</span>
              <button data-dom="${escapeHtml(d.domain_id)}" class="save-dom-btn px-3 py-1 rounded-full bg-zinc-200 dark:bg-[#1E1F20] hover:bg-blue-600 hover:text-white text-[11px] transition">Salvează</button>
            </div>
            <textarea data-dom-txt="${escapeHtml(d.domain_id)}" rows="3" class="w-full rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-300 dark:border-zinc-700 p-2.5 text-xs outline-none">${escapeHtml(d.system_prompt)}</textarea>
          </div>
        `).join("")}
      </section>
    </div>`;

  modal.classList.remove("hidden");

  contentEl.querySelector("#closeSettingsBtn").onclick = () => modal.classList.add("hidden");
  contentEl.querySelector("#modalThemeBtn").onclick = (e) => {
    onToggleTheme();
    e.target.textContent = document.documentElement.classList.contains("dark") ? "🌙 Dark Mode" : "☀️ Light Mode";
  };
  contentEl.querySelectorAll(".preset-btn").forEach((b) => {
    b.onclick = () => {
      const [kind, val] = b.dataset.fill.split(":");
      if (kind === "gem") contentEl.querySelector("#setGemModel").value = val;
      else contentEl.querySelector("#setXaiModel").value = val;
    };
  });
  contentEl.querySelector("#saveApiBtn").onclick = async () => {
    const msg = contentEl.querySelector("#saveApiMsg");
    msg.textContent = "Se salvează…";
    try {
      await apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          gemini_api_key: contentEl.querySelector("#setGemKey").value,
          gemini_model: contentEl.querySelector("#setGemModel").value,
          xai_api_key: contentEl.querySelector("#setXaiKey").value,
          xai_model: contentEl.querySelector("#setXaiModel").value,
        }),
      });
      msg.textContent = "Salvat în .env ✓";
      onSaved();
    } catch (err) {
      msg.textContent = `Eroare: ${err.message}`;
    }
  };
  contentEl.querySelectorAll(".save-dom-btn").forEach((btn) => {
    btn.onclick = async () => {
      const did = btn.dataset.dom;
      const val = contentEl.querySelector(`[data-dom-txt="${did}"]`).value;
      btn.textContent = "…";
      await apiFetch(`/api/domains/${did}`, {
        method: "PUT",
        body: JSON.stringify({ system_prompt: val }),
      });
      btn.textContent = "Salvat ✓";
      setTimeout(() => { btn.textContent = "Salvează"; }, 1200);
      onSaved();
    };
  });
}
