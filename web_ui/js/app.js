import { apiFetch, getToken, setToken, streamChat, uploadFile } from "./api.js";
import { bindCopyButtons, createMessageEl, renderMarkdown, renderWelcome, setBubbleOptimizedPrompt } from "./chat.js";
import { renderMissionDrawer } from "./mission.js";
import { openSettingsModal } from "./settings.js";
import { renderDomains, renderHistory } from "./sidebar.js";
import { autoResizeTextarea, initTheme, renderAttachmentChips, toggleTheme } from "./ui_helpers.js";

const state = {
  domains: [], activeDomainId: "social", conversations: [], activeCid: "",
  messages: [], mode: "gemini_to_grok", attachments: [], isStreaming: false,
};
const $ = (id) => document.getElementById(id);
const activeDomain = () => state.domains.find((d) => d.domain_id === state.activeDomainId) || state.domains[0];
const scrollToBottom = () => { const s = $("chatScroll"); s.scrollTop = s.scrollHeight; };
const showAuth = () => $("authModal").classList.remove("hidden");

function syncDomainHeader() {
  const d = activeDomain();
  if (!d) return;
  $("activeDomainIcon").textContent = d.icon || "✨";
  $("activeDomainName").textContent = d.name;
}

function redrawAttachments() {
  renderAttachmentChips($("attachmentChips"), state.attachments, (idx) => {
    state.attachments.splice(idx, 1);
    redrawAttachments();
  });
}

function refreshChatView() {
  const container = $("chatContainer");
  container.innerHTML = "";
  if (!state.messages.length) {
    renderWelcome(container, activeDomain(), (suggestion) => {
      $("promptInput").value = suggestion;
      autoResizeTextarea($("promptInput"));
      $("promptInput").focus();
    });
    return;
  }
  for (const m of state.messages) container.appendChild(createMessageEl(m));
  scrollToBottom();
}

function selectDomain(d) {
  state.activeDomainId = d.domain_id;
  state.activeCid = "";
  state.messages = [];
  syncDomainHeader();
  renderDomains($("domainsList"), state.domains, state.activeDomainId, selectDomain);
  refreshChatView();
  $("sidebar").classList.remove("mobile-open");
}

async function loadBootstrap() {
  const [domRes, convRes] = await Promise.all([apiFetch("/api/domains"), apiFetch("/api/conversations")]);
  state.domains = domRes.domains || [];
  state.conversations = convRes.conversations || [];
  if (!state.domains.some((d) => d.domain_id === state.activeDomainId) && state.domains[0]) {
    state.activeDomainId = state.domains[0].domain_id;
  }
  syncDomainHeader();
  renderDomains($("domainsList"), state.domains, state.activeDomainId, selectDomain);
  redrawHistory();
  refreshChatView();
}

function redrawHistory() {
  renderHistory($("historyList"), state.conversations, state.activeCid, {
    onSelect: async (conv) => {
      state.activeCid = conv.conversation_id;
      state.activeDomainId = conv.domain_id || state.activeDomainId;
      syncDomainHeader();
      const res = await apiFetch(`/api/conversations/${conv.conversation_id}/messages`);
      state.messages = res.messages || [];
      redrawHistory();
      refreshChatView();
      $("sidebar").classList.remove("mobile-open");
    },
    onRename: async (conv) => {
      const next = prompt("Titlu nou pentru conversație:", conv.title);
      if (!next) return;
      await apiFetch(`/api/conversations/${conv.conversation_id}`, { method: "PATCH", body: JSON.stringify({ title: next }) });
      state.conversations = (await apiFetch("/api/conversations")).conversations || [];
      redrawHistory();
    },
    onDelete: async (conv) => {
      if (!confirm(`Ștergi conversația "${conv.title}"?`)) return;
      await apiFetch(`/api/conversations/${conv.conversation_id}`, { method: "DELETE" });
      if (state.activeCid === conv.conversation_id) { state.activeCid = ""; state.messages = []; refreshChatView(); }
      state.conversations = (await apiFetch("/api/conversations")).conversations || [];
      redrawHistory();
    },
  });
}

async function handleSend() {
  if (state.isStreaming) return;
  const promptText = $("promptInput").value.trim();
  if (!promptText) return;

  const attachments = [...state.attachments];
  state.attachments = [];
  redrawAttachments();
  $("promptInput").value = "";
  autoResizeTextarea($("promptInput"));

  if (!state.messages.length) $("chatContainer").innerHTML = "";
  const userMsg = { role: "user", content: promptText, attachments };
  state.messages.push(userMsg);
  $("chatContainer").appendChild(createMessageEl(userMsg));

  const aiLabel = state.mode === "gemini_to_grok" ? "Gemini → Grok" : state.mode === "direct_grok" ? "Grok" : "Gemini";
  const aiMsg = { role: "assistant", content: "", mode: state.mode, provider_label: aiLabel, optimized_prompt: "" };
  const bubble = createMessageEl(aiMsg);
  $("chatContainer").appendChild(bubble);
  const statusEl = bubble.querySelector(".status-line");
  const mdEl = bubble.querySelector(".md-body");
  const errEl = bubble.querySelector(".error-slot");
  scrollToBottom();

  state.isStreaming = true;
  $("sendBtn").disabled = true;
  let fullText = "";

  try {
    await streamChat(
      { conversation_id: state.activeCid, domain_id: state.activeDomainId, mode: state.mode, prompt: promptText, attachments },
      (evt) => {
        if (evt.type === "meta" && evt.conversation) {
          state.activeCid = evt.conversation.conversation_id;
          const idx = state.conversations.findIndex((c) => c.conversation_id === state.activeCid);
          if (idx >= 0) state.conversations[idx] = evt.conversation;
          else state.conversations.unshift(evt.conversation);
          redrawHistory();
        } else if (evt.type === "status") {
          statusEl.classList.remove("hidden");
          statusEl.innerHTML = `<span class="typing-dot"></span><span>${evt.message}</span>`;
        } else if (evt.type === "optimized_prompt") {
          aiMsg.optimized_prompt = evt.text;
          setBubbleOptimizedPrompt(bubble, evt.text);
        } else if (evt.type === "delta") {
          statusEl.classList.add("hidden");
          fullText += evt.text;
          mdEl.innerHTML = renderMarkdown(fullText);
          bindCopyButtons(bubble);
          scrollToBottom();
        } else if (evt.type === "done") {
          statusEl.classList.add("hidden");
          aiMsg.content = evt.full_text || fullText;
          aiMsg.model_used = evt.model || "";
          state.messages.push(aiMsg);
        } else if (evt.type === "error") {
          statusEl.classList.add("hidden");
          errEl.classList.remove("hidden");
          errEl.textContent = evt.message;
        }
      }
    );
  } catch (err) {
    statusEl.classList.add("hidden");
    if (err.status === 401) showAuth();
    else { errEl.classList.remove("hidden"); errEl.textContent = `Eroare conexiune: ${err.message}`; }
  } finally {
    state.isStreaming = false;
    $("sendBtn").disabled = false;
    scrollToBottom();
  }
}

async function tryBoot() {
  if (!getToken()) return showAuth();
  try { await apiFetch("/api/auth/verify"); $("authModal").classList.add("hidden"); await loadBootstrap(); }
  catch { showAuth(); }
}

function bindEvents() {
  $("authSubmitBtn").onclick = async () => {
    setToken($("authTokenInput").value);
    $("authError").classList.add("hidden");
    try { await apiFetch("/api/auth/verify"); $("authModal").classList.add("hidden"); await loadBootstrap(); }
    catch { $("authError").textContent = "Token invalid."; $("authError").classList.remove("hidden"); }
  };
  $("collapseSidebarBtn").onclick = () => $("sidebar").classList.toggle("collapsed");
  $("mobileMenuBtn").onclick = () => $("sidebar").classList.toggle("mobile-open");
  $("themeToggleBtn").onclick = () => toggleTheme($("themeToggleBtn"));
  $("newChatBtn").onclick = () => { state.activeCid = ""; state.messages = []; redrawHistory(); refreshChatView(); };
  $("promptInput").addEventListener("input", () => autoResizeTextarea($("promptInput")));
  $("promptInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } });
  $("sendBtn").onclick = handleSend;
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.onclick = () => {
      state.mode = btn.dataset.mode;
      document.querySelectorAll(".mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
    };
  });
  $("attachBtn").onclick = () => $("fileInput").click();
  $("fileInput").onchange = async (e) => {
    for (const file of e.target.files) state.attachments.push(await uploadFile(file));
    e.target.value = "";
    redrawAttachments();
  };
  $("openSettingsBtn").onclick = () => openSettingsModal($("settingsModal"), $("settingsContent"), state.domains, loadBootstrap, () => toggleTheme($("themeToggleBtn")));
  $("openMissionBtn").onclick = () => {
    $("missionDrawer").classList.remove("hidden");
    renderMissionDrawer($("missionBody"), (n) => {
      $("approvalBadge").textContent = n;
      $("approvalBadge").classList.toggle("hidden", n <= 0);
    });
  };
  $("closeMissionBtn").onclick = () => $("missionDrawer").classList.add("hidden");
}

initTheme($("themeToggleBtn"));
bindEvents();
tryBoot();
