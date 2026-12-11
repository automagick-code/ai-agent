// Model Hub right column detail panel.
import { api, h, $ } from "./api.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";

let currentRepo = null;
let serverState = null;
let scan = null;
let progressTimer = null;

export function setServerState(s) { serverState = s; }
export function setScan(s) { scan = s; }

export function showDetail(item) {
  stopProgress();
  const detail = $("hubDetail");
  detail.replaceChildren();

  if (typeof item === "string") {
    // Download tab — repo string from HF search
    renderHubRepo(detail, item);
  } else {
    // Installed model from /api/models
    renderInstalledModel(detail, item);
  }
}

// ---- Hub repo (Download tab) ----

async function renderHubRepo(container, repo) {
  currentRepo = repo;
  container.replaceChildren();

  const topRow = h("div", { class: "detail-top" },
    h("span", { class: "detail-repo-link muted" }, `huggingface.co/${repo}`),
    h("span", {}, h("button", { class: "btn small", type: "button", onclick: () => window.open(`https://huggingface.co/${repo}`, "_blank", "noopener") }, "Open page ↗"))
  );
  container.append(topRow);

  // Download pill dropdown
  const pillBox = h("div", { class: "ms-wrap detail-pill-wrap" });
  const pillBtn = h("button", {
    class: "ms-pill", type: "button",
    onclick: () => toggleDropdown(pillBox),
  }, 'Quants · loading… ▾');

  const dropList = h("div", { class: "ms-list detail-dropdown" });
  pillBox.replaceChildren(pillBtn, dropList);
  container.append(pillBox);

  try {
    const info = await api(`/api/hf/repo?repo=${encodeURIComponent(repo)}`);
    const quants = info.quants || [];
    pillBtn.textContent = `Quants · ${quants.length} available ▾`;

    dropList.replaceChildren();
    if (quants.length === 0) {
      dropList.append(h("div", { class: "ms-empty" }, "No quants found."));
      return;
    }

    quants.forEach((q) => {
      const sizeGb = (q.size_bytes / (1024 ** 3)).toFixed(1);
      const installed = q.installed;
      dropList.append(h("div", { class: "ms-row" },
        h("span", {}, `${q.quant} · ${sizeGb} GB`),
        h("span", { class: installed ? "muted" : "" }, installed ? "✓ installed" : "not downloaded"),
        installed
          ? h("button", { class: "btn small", type: "button", title: "Load this model", onclick: () => playInstalled(repo, q.key) }, "▶")
          : h("button", { class: "btn small", type: "button", title: "Download this quant", onclick: () => doDownload(repo, q.quant) }, "⬇")
      ));
    });
  } catch (e) {
    pillBtn.textContent = `Quants · error`;
    dropList.append(h("div", { class: "ms-empty" }, e.message));
  }

  // Readme box
  const readmeBox = h("div", { class: "detail-readme-wrap" });
  container.append(readmeBox);

  try {
    const data = await api(`/api/hf/readme?repo=${encodeURIComponent(repo)}`);
    const pre = h("pre", { style: "white-space: pre-wrap; overflow-y: auto; flex: 1; min-height: 0;" }, "");
    readmeBox.replaceChildren(pre);
    if (data.text) pre.textContent = data.text;
  } catch (e) {
    readmeBox.replaceChildren(h("pre", {}, e.message));
  }

  // Progress bar
  container.append(progressBar());
  checkProgress();
}

// ---- Installed model ----

function renderInstalledModel(container, m) {
  currentRepo = null;
  container.replaceChildren();

  const topRow = h("div", { class: "detail-top" },
    h("span", { class: "detail-repo-link muted" }, m.name),
    h("span", {}, `Folder: ${m.source === "hub" ? "HF cache" : m.root || "local"}`)
  );
  container.append(topRow);

  if (m.quants.length === 0) {
    container.append(h("div", { class: "ms-empty" }, "No quants."));
    return;
  }

  const list = h("div", { class: "ms-list" });
  m.quants.forEach((q) => {
    const loaded = serverState && serverState.server.key === q.key && serverState.server.state !== "idle";
    list.append(h("div", { class: "ms-row" },
      h("span", {}, `${q.quant} · ${q.size_gb} GB`),
      playButton({
        state: loaded ? serverState.server.state : "idle",
        onPlay: () => loadQuant(m, q).catch(() => {}),
        onStop: doStop,
      })
    ));
  });
  container.append(list);
}

// ---- Progress bar ----

function progressBar() {
  const wrap = h("div", { class: "detail-progress-wrap" });
  const bar = h("div", { class: "detail-bar-bg" }, h("div", { class: "detail-bar-fill" }, ""));
  const info = h("div", { class: "detail-progress-info muted small" }, "");
  const cancelBtn = h("button", { class: "btn small", type: "button", onclick: doCancel, style: "margin-top:4px;" }, "Cancel");
  wrap.replaceChildren(bar, info, cancelBtn);
  return wrap;
}

function updateProgressUI(st) {
  const wrap = document.querySelector(".detail-progress-wrap");
  if (!wrap) return;
  const bar = wrap.querySelector(".detail-bar-fill");
  const info = wrap.querySelector(".detail-progress-info");
  if (bar && st.percent != null) bar.style.width = `${Math.max(0, Math.min(100, st.percent))}%`;
  if (info) {
    if (st.state === "done") info.textContent = "Download complete.";
    else if (st.state === "error") info.textContent = `Error: ${st.error || "unknown"}`;
    else if (st.state === "running") info.textContent = `${(st.bytes_done / (1024 ** 3)).toFixed(1)} GB / ${(st.bytes_total / (1024 ** 3)).toFixed(1)} GB`;
  }
}

async function checkProgress() {
  stopProgress();
  try {
    const st = await api("/api/hf/progress");
    if (st.state === "running") {
      updateProgressUI(st);
      progressTimer = setTimeout(checkProgress, 1000);
    } else if (st.state === "done" && currentRepo) {
      // Reload models list and redraw
      const s = await api("/api/models?refresh=1");
      if (scan) scan.models = s.models;
      updateProgressUI(st);
    } else {
      updateProgressUI(st);
    }
  } catch { /* ignore transient errors */ }
}

function stopProgress() {
  if (progressTimer) { clearTimeout(progressTimer); progressTimer = null; }
}

async function doCancel() {
  try { await api("/api/hf/cancel", {}); } catch { /* ignore */ }
}

async function doDownload(repo, quant) {
  try { await api("/api/hf/download", { repo, quant }); } catch { /* ignore */ }
}

async function playInstalled(repo, key) {
  // Find this model in the scan and play its matching quant
  if (!scan) return;
  const m = scan.models.find((m) => m.id === repo);
  if (!m) return;
  const q = m.quants.find((qq) => qq.key === key);
  if (q) {
    try { await loadQuant(m, q); } catch { /* ignore */ }
  }
}

// ---- Dropdown toggle ----

function toggleDropdown(wrap) {
  const dropList = wrap.querySelector(".detail-dropdown");
  if (!dropList) return;
  const open = dropList.classList.toggle("open");
  // Position absolute — already handled by CSS
}
