// Model Hub left column: folder, pills, search, list rows.
import { api, h, fmt, $ } from "./api.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";

let scan = null;
let serverState = null;
let tab = "installed"; // "installed" | "download"
let selectedKey = null;
let downloadResults = [];

// Called by models.js when a row is clicked.
export function showDetail(_key) {
  // Stub — step 4 fills this in.
}

export async function init() {
  await refreshDir();
  bindFolder();
  bindPills();
  bindSearch();
  document.getElementById("rescanLink").addEventListener("click", (e) => {
    e.preventDefault();
    refreshModels(true);
  });
}

async function refreshDir() {
  try {
    const data = await api("/api/models-dir");
    $("modelsDirInput").value = data.path || "";
  } catch { /* ignore */ }
}

function bindFolder() {
  $("pickFolderBtn").addEventListener("click", async () => {
    try {
      const data = await api("/api/pick-folder", {});
      $("modelsDirInput").value = data.path;
      await api("/api/models-dir", { path: data.path });
      refreshModels(true);
    } catch { /* cancelled or error */ }
  });

  $("modelsDirInput").addEventListener("change", async () => {
    const val = $("modelsDirInput").value.trim();
    if (val) {
      try { await api("/api/models-dir", { path: val }); refreshModels(true); } catch { /* ignore */ }
    }
  });
}

function bindPills() {
  document.querySelectorAll(".hub-pills .ms-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      tab = btn.dataset.tab;
      document.querySelectorAll(".hub-pills .ms-pill").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      $("searchBox").value = "";
      selectedKey = null;
      renderList();
    });
  });
}

function bindSearch() {
  $("searchBox").addEventListener("keydown", async (e) => {
    if (e.key === "Enter" && tab === "download") {
      const q = e.target.value.trim();
      if (!q) return;
      try {
        downloadResults = (await api(`/api/hf/search?q=${encodeURIComponent(q)}`)).results || [];
      } catch { downloadResults = []; }
      renderList();
    } else {
      selectedKey = null;
      renderList();
    }
  });
}

export function setScan(s) { scan = s; }
export function setServerState(s) { serverState = s; }

async function refreshModels(force) {
  try {
    scan = await api("/api/models?refresh=" + (force ? 1 : 0));
    renderList();
  } catch (e) {
    $("hubList").replaceChildren(h("div", { class: "hub-row empty-msg" }, e.message));
  }
}

function isModelRunning(modelId) {
  if (!serverState) return false;
  const s = serverState.server;
  if (s.state === "idle") return false;
  // Check if any quant of this model is running
  if (scan) {
    for (const m of scan.models) {
      if (m.id === modelId) {
        for (const q of m.quants) {
          if (s.key === q.key && s.state !== "idle") return true;
        }
      }
    }
  }
  return false;
}

function renderList() {
  const list = $("hubList");
  list.replaceChildren();

  if (tab === "installed") {
    renderInstalled(list);
  } else {
    renderDownload(list);
  }
}

function renderInstalled(container) {
  const query = ($("searchBox").value || "").toLowerCase();
  const models = scan ? scan.models.filter((m) => {
    if (!query) return true;
    return m.name.toLowerCase().includes(query) || m.id.toLowerCase().includes(query);
  }) : [];

  if (!models.length) {
    container.append(h("div", { class: "hub-row empty-msg" }, h("span", { class: "hub-row-title" }, "No models found.")));
    return;
  }

  models.forEach((m) => {
    const running = isModelRunning(m.id);
    const firstQuant = m.quants[0];
    const row = h("div", {
      class: "hub-row" + (selectedKey === m.id ? " selected" : ""),
      onclick: () => selectModel(m.id),
    },
      h("div", { class: "hub-row-info" },
        h("div", { class: "hub-row-title" }, m.name),
        h("div", { class: "hub-row-sub" }, `${m.id} · ${m.quants.length} quant${m.quants.length > 1 ? "s" : ""}`)
      ),
      playButton({
        state: running && firstQuant ? (serverState.server.state === "starting" ? "starting" : "ready") : "idle",
        onPlay: () => playFirst(m),
        onStop: doStop,
        disabled: !firstQuant,
      })
    );
    container.append(row);
  });
}

function renderDownload(container) {
  if (!downloadResults.length) {
    container.append(h("div", { class: "hub-row empty-msg" },
      h("span", { class: "hub-row-title" }, "Type a search term and press Enter.")
    ));
    return;
  }

  downloadResults.forEach((r) => {
    const row = h("div", {
      class: "hub-row" + (selectedKey === r.repo ? " selected" : ""),
      onclick: () => selectRepo(r.repo),
    },
      h("div", { class: "hub-row-info" },
        h("div", { class: "hub-row-title" }, r.repo),
        h("div", { class: "hub-row-sub" }, `${fmt(r.downloads)} downloads`)
      )
    );
    container.append(row);
  });
}

function selectModel(key) {
  selectedKey = key;
  renderList();
  showDetail(key);
}

function selectRepo(repo) {
  selectedKey = repo;
  renderList();
  showDetail(repo);
}

async function playFirst(m) {
  try { await loadQuant(m, m.quants[0]); } catch (e) { /* ignore */ }
}

async function doStop() {
  try { await stopModel(); } catch { /* ignore */ }
}
