export function initTheme(toggleBtn) {
  const saved = localStorage.getItem("mc_theme") || "dark";
  document.documentElement.classList.toggle("dark", saved === "dark");
  toggleBtn.textContent = saved === "dark" ? "🌙" : "☀️";
}

export function toggleTheme(toggleBtn) {
  const dark = !document.documentElement.classList.contains("dark");
  document.documentElement.classList.toggle("dark", dark);
  localStorage.setItem("mc_theme", dark ? "dark" : "light");
  toggleBtn.textContent = dark ? "🌙" : "☀️";
}

export function renderAttachmentChips(box, attachments, onRemove) {
  box.innerHTML = "";
  attachments.forEach((a, idx) => {
    const chip = document.createElement("span");
    chip.className = "inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-zinc-200 dark:bg-[#1E1F20] text-xs";
    chip.innerHTML = `📎 ${a.filename} <button class="hover:text-red-400">×</button>`;
    chip.querySelector("button").onclick = () => onRemove(idx);
    box.appendChild(chip);
  });
}

export function autoResizeTextarea(ta) {
  ta.style.height = "auto";
  ta.style.height = `${Math.min(ta.scrollHeight, 192)}px`;
}
