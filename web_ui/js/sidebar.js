export function renderDomains(container, domains, activeId, onSelect) {
  container.innerHTML = "";
  for (const d of domains) {
    const active = d.domain_id === activeId;
    const btn = document.createElement("button");
    btn.className = `w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-left transition ${
      active
        ? "bg-blue-500/15 text-blue-600 dark:text-blue-300 font-medium"
        : "hover:bg-zinc-200 dark:hover:bg-[#2B2C2E]"
    }`;
    btn.innerHTML = `<span class="text-base shrink-0">${escapeHtml(d.icon)}</span><span class="sidebar-label truncate">${escapeHtml(d.name)}</span>`;
    btn.title = d.description || d.name;
    btn.addEventListener("click", () => onSelect(d));
    container.appendChild(btn);
  }
}

export function renderHistory(container, conversations, activeCid, handlers) {
  container.innerHTML = "";
  if (!conversations.length) {
    container.innerHTML = `<div class="sidebar-label px-2 text-xs text-zinc-500">Nicio conversație încă.</div>`;
    return;
  }

  const order = ["Azi", "Ieri", "Ultimele 7 zile", "Mai vechi"];
  const groups = {};
  for (const c of conversations) {
    const g = c.group || "Azi";
    (groups[g] ||= []).push(c);
  }

  for (const label of order) {
    const items = groups[label];
    if (!items || !items.length) continue;

    const section = document.createElement("div");
    section.className = "sidebar-label";
    const heading = document.createElement("div");
    heading.className = "px-2 mb-1 text-[11px] font-medium text-zinc-500 dark:text-zinc-500";
    heading.textContent = label;
    section.appendChild(heading);

    for (const conv of items) {
      const row = document.createElement("div");
      const active = conv.conversation_id === activeCid;
      row.className = `group flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-sm cursor-pointer transition ${
        active
          ? "bg-zinc-300/60 dark:bg-[#2B2C2E] font-medium"
          : "hover:bg-zinc-200/80 dark:hover:bg-[#2B2C2E]/70"
      }`;

      const title = document.createElement("span");
      title.className = "flex-1 truncate";
      title.textContent = conv.title || "Chat nou";
      title.addEventListener("click", () => handlers.onSelect(conv));

      const actions = document.createElement("div");
      actions.className = "hidden group-hover:flex items-center gap-0.5 shrink-0";

      const editBtn = document.createElement("button");
      editBtn.className = "p-1 rounded hover:bg-zinc-300 dark:hover:bg-zinc-700 text-xs";
      editBtn.title = "Redenumește";
      editBtn.textContent = "✏️";
      editBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        handlers.onRename(conv);
      });

      const delBtn = document.createElement("button");
      delBtn.className = "p-1 rounded hover:bg-red-500/20 text-xs";
      delBtn.title = "Șterge";
      delBtn.textContent = "🗑️";
      delBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        handlers.onDelete(conv);
      });

      actions.append(editBtn, delBtn);
      row.append(title, actions);
      section.appendChild(row);
    }
    container.appendChild(section);
  }
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}
