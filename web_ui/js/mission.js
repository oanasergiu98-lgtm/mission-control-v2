import { apiFetch, getToken } from "./api.js";

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

export async function renderMissionDrawer(bodyEl, onBadgeUpdate) {
  bodyEl.innerHTML = `<div class="text-xs text-zinc-500">Se încarcă telemetria PC…</div>`;
  try {
    const [tel, apr, inbox] = await Promise.all([
      apiFetch("/api/mission/telemetry"),
      apiFetch("/api/mission/approvals"),
      apiFetch("/api/mission/inbox"),
    ]);
    const pending = (apr.items || []).filter((i) => i.status === 1);
    onBadgeUpdate(pending.length);

    const gpu = tel.gpu || {};
    const comfy = tel.comfyui || {};
    const vramPct = gpu.vram_total_mb ? Math.round((gpu.vram_used_mb / gpu.vram_total_mb) * 100) : 0;

    bodyEl.innerHTML = `
      <div class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-2 text-xs">
        <div class="font-semibold text-sm flex justify-between">
          <span>${escapeHtml(gpu.name || "GPU")}</span>
          <span class="text-cyan-400">${gpu.temperature_c ?? 0}°C</span>
        </div>
        <div>Utilizare: <b>${gpu.utilization_pct ?? 0}%</b> • VRAM: <b>${gpu.vram_used_mb ?? 0}/${gpu.vram_total_mb ?? 0} MB</b> (${vramPct}%)</div>
        <div class="h-1.5 rounded-full bg-zinc-300 dark:bg-zinc-800 overflow-hidden"><div class="h-full bg-blue-500" style="width:${vramPct}%"></div></div>
        <div>RAM: <b>${tel.ram_used_gb}/${tel.ram_total_gb} GB</b> (${tel.ram_percent}%) • Disc liber: <b>${tel.disk_free_gb} GB</b></div>
        <div>Tailscale: <code>${escapeHtml(tel.tailscale_ip || "N/A")}</code></div>
      </div>

      <div class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-2 text-xs">
        <div class="flex justify-between items-center">
          <span class="font-semibold text-sm">ComfyUI</span>
          <span class="${comfy.online ? "text-emerald-400" : "text-zinc-400"}">${comfy.online ? "Online" : "Offline"}</span>
        </div>
        <div class="flex gap-2">
          <button data-comfy="start" class="comfy-btn flex-1 py-1.5 rounded-full bg-zinc-200 dark:bg-[#1E1F20] hover:bg-blue-600 hover:text-white transition">Start</button>
          <button data-comfy="interrupt" class="comfy-btn flex-1 py-1.5 rounded-full bg-zinc-200 dark:bg-[#1E1F20] hover:bg-amber-600 hover:text-white transition">Interrupt</button>
          <button data-comfy="free_vram" class="comfy-btn flex-1 py-1.5 rounded-full bg-zinc-200 dark:bg-[#1E1F20] hover:bg-emerald-600 hover:text-white transition">Free VRAM</button>
        </div>
        <button id="shotBtn" class="w-full py-1.5 rounded-full bg-blue-600/20 text-blue-500 dark:text-blue-300 font-medium mt-1">Captură ecran live</button>
        <div id="shotSlot" class="mt-2"></div>
      </div>

      <div class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-2 text-xs">
        <div class="font-semibold text-sm">Aprobări în așteptare (${pending.length})</div>
        ${pending.length === 0 ? `<div class="text-zinc-500">Nicio aprobare în coadă.</div>` : pending.map((a) => `
          <div class="p-2.5 rounded-xl bg-white dark:bg-[#1E1F20] border border-zinc-200 dark:border-zinc-800 space-y-1.5">
            <div>${escapeHtml(a.summary)}</div>
            <div class="flex gap-2">
              <button data-apr="${escapeHtml(a.approval_id)}" data-dec="approve" class="apr-btn px-3 py-1 rounded-full bg-emerald-600 text-white">Aprobă</button>
              <button data-apr="${escapeHtml(a.approval_id)}" data-dec="reject" class="apr-btn px-3 py-1 rounded-full bg-red-600/80 text-white">Respinge</button>
            </div>
          </div>
        `).join("")}
      </div>

      <div class="p-4 rounded-2xl bg-[#F0F4F9] dark:bg-[#131314] border border-zinc-200 dark:border-zinc-800 space-y-2 text-xs">
        <div class="flex justify-between items-center">
          <span class="font-semibold text-sm">Inbox (${(inbox.items || []).length})</span>
          <button id="syncInboxBtn" class="px-3 py-1 rounded-full bg-zinc-200 dark:bg-[#1E1F20] hover:bg-blue-600 hover:text-white">Sync</button>
        </div>
        ${(inbox.items || []).slice(0, 5).map((m) => `
          <div class="p-2 rounded-lg bg-white dark:bg-[#1E1F20]"><b>${escapeHtml(m.sender_name)}</b>: ${escapeHtml(m.incoming_text)}</div>
        `).join("") || `<div class="text-zinc-500">Inbox gol.</div>`}
      </div>`;

    bodyEl.querySelectorAll(".comfy-btn").forEach((b) => {
      b.onclick = async () => {
        await apiFetch(`/api/mission/comfy/${b.dataset.comfy}`, { method: "POST" });
        setTimeout(() => renderMissionDrawer(bodyEl, onBadgeUpdate), 600);
      };
    });
    bodyEl.querySelector("#shotBtn").onclick = () => {
      const slot = bodyEl.querySelector("#shotSlot");
      slot.innerHTML = `<img src="/api/mission/screenshot?token=${encodeURIComponent(getToken())}&t=${Date.now()}" class="w-full rounded-xl border border-zinc-700" alt="PC Screenshot" />`;
    };
    bodyEl.querySelectorAll(".apr-btn").forEach((b) => {
      b.onclick = async () => {
        await apiFetch(`/api/mission/approvals/${b.dataset.apr}`, {
          method: "POST",
          body: JSON.stringify({ decision: b.dataset.dec }),
        });
        renderMissionDrawer(bodyEl, onBadgeUpdate);
      };
    });
    bodyEl.querySelector("#syncInboxBtn").onclick = async () => {
      await apiFetch("/api/mission/inbox/sync", { method: "POST" });
      renderMissionDrawer(bodyEl, onBadgeUpdate);
    };
  } catch (err) {
    bodyEl.innerHTML = `<div class="text-xs text-red-400">Eroare: ${escapeHtml(err.message)}</div>`;
  }
}
