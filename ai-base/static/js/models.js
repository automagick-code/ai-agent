// Models page: scanned models with their quants, and the inline load bar.
import { api, h, fmt, $ } from "./api.js";

let scan = null;
let st = null;
let customSaving = false; // debounce flag for custom args save

export function init() {
  $("rescan").onclick = () => refresh(true);
  $("logRefresh").onclick = showLog;
  $("logBox").addEventListener("toggle", () => $("logBox").open && showLog());

  // Load bar controls
  $("lbModel").onchange = () => populateQuants();
  $("lbQuant").onchange = () => previewCmd();
  $("lbPreview").onclick = previewCmd;
  $("lbLoad").onclick = doLoad;
  $("lbStop").onclick = doStop;
  // Save custom args on blur (debounced)
  $("lbCustom").addEventListener("blur", saveCustomArgs);
}

export function onShow() {
  refresh(false);
  updateLoadBarState();
  // Restore last custom args for the selected quant
  const quantKey = $("lbQuant").value;
  if (quantKey) {
    api("/api/config/values?quant=" + encodeURIComponent(quantKey)).then((data) => {
      const cust = (data.values || []).find((v) => v.id === "custom_args");
      if (cust && cust.value) $("lbCustom").value = cust.value;
    }).catch(() => {});
  }
}

export function onState(s) {
  const changed = !st || st.server.key !== s.server.key || st.server.state !== s.server.state;
  st = s;
  if (scan && changed) render();
  updateLoadBarState();
  if ($("logBox").open && s.server.state === "starting") showLog();
}

function updateLoadBarState() {
  const busy = st && st.server.state !== "idle";
  $("lbLoad").disabled = !!busy;
  $("lbStop").disabled = !busy;
  $("lbPreview").disabled = !!busy;
  if (busy) {
    $("lbCmd").value = `Running: ${st.server.label || ""} (${st.server.state})`;
  }
}

async function refresh(force) {
  try {
    scan = await api("/api/models?refresh=" + (force ? 1 : 0));
    render();
  } catch (e) {
    $("modelList").replaceChildren(h("div", { class: "error" }, e.message));
  }
}

function render() {
  $("modelsDir").textContent = `Folder: ${scan.root}`;
  const warn = $("warnings");
  warn.classList.toggle("hidden", !scan.warnings.length);
  warn.replaceChildren(...scan.warnings.map((w) => h("div", {}, w)));
  const list = $("modelList");
  list.replaceChildren();
  if (!scan.models.length) {
    list.append(h("div", { class: "empty" }, "No models found in this folder.", h("br"),
      "Change the folder in Settings, or add .gguf files and press Rescan."));
  }
  scan.models.forEach((m) => list.append(card(m)));
}

function card(m) {
  const i = m.info || {};
  const badges = [i.architecture, i.moe && "MoE", m.vision && "vision",
    i.context_length && `${fmt(i.context_length)} ctx max`, m.source === "hub" ? "HF cache" : "local"].filter(Boolean);
  return h("div", { class: "card" },
    h("div", { class: "card-head" },
      h("div", {}, h("div", { class: "card-title" }, m.name), h("div", { class: "muted small" }, m.id)),
      h("div", { class: "badges" }, badges.map((b) => h("span", { class: "badge" }, b)))),
    h("div", { class: "quants" }, m.quants.map((q) => quantRow(m, q))));
}

function quantRow(m, q) {
  const loaded = st && st.server.key === q.key && st.server.state !== "idle";
  return h("div", { class: "quant" + (loaded ? " loaded" : "") },
    h("span", { class: "q-name" }, q.quant),
    h("span", {}, `${q.size_gb} GB` + (q.shards > 1 ? ` · ${q.shards} parts` : "")),
    h("span", { class: "q-file muted small", title: q.path }, q.file),
    loaded
      ? h("button", { class: "btn small", onclick: doStop }, "Unload")
      : h("button", { class: "btn small primary", onclick: () => selectQuant(m, q) }, "Load"));
}

// Pre-select a model + quant in the load bar (called from quant row "Load" button).
function selectQuant(m, q) {
  $("lbModel").value = m.id;
  populateQuants();
  setTimeout(() => { $("lbQuant").value = q.key; previewCmd(); }, 30);
}

function populateQuants() {
  const sel = $("lbQuant");
  sel.replaceChildren(h("option", { value: "" }, "— pick —"));
  const modelId = $("lbModel").value;
  if (!modelId) return;
  const m = scan.models.find((x) => x.id === modelId);
  if (!m) return;
  m.quants.forEach((q) => {
    sel.append(h("option", { value: q.key }, `${q.quant} (${q.size_gb} GB)`));
  });
}

async function previewCmd() {
  const quantKey = $("lbQuant").value;
  if (!quantKey) return;
  try {
    const data = await api("/api/config/preview?quant=" + encodeURIComponent(quantKey));
    $("lbCmd").value = data.command || "(empty command)";
    const warnEl = $("lbWarnings");
    if (data.warnings && data.warnings.length) {
      warnEl.classList.remove("hidden");
      warnEl.replaceChildren(...data.warnings.map((w) => h("span", {}, w, " ")));
    } else {
      warnEl.classList.add("hidden");
      warnEl.textContent = "";
    }
  } catch (e) {
    $("lbCmd").value = `Error: ${e.message}`;
    $("lbWarnings").classList.remove("hidden");
    $("lbWarnings").textContent = e.message;
  }
}

async function doLoad() {
  const quantKey = $("lbQuant").value;
  if (!quantKey) return;
  // Find the model_key from scan
  let modelKey = "";
  for (const m of scan.models) {
    for (const q of m.quants) {
      if (q.key === quantKey) { modelKey = m.id; break; }
    }
    if (modelKey) break;
  }
  try {
    const custom = $("lbCustom").value.trim();
    await api("/api/load", { model_key: modelKey, quant: quantKey, custom_args: custom });
    $("lbCmd").value = "Loading…";
    updateLoadBarState();
  } catch (e) {
    $("lbWarnings").classList.remove("hidden");
    $("lbWarnings").textContent = e.message;
  }
}

async function doStop() {
  try { await api("/api/stop", {}); } catch { /* ignore */ }
}

async function saveCustomArgs() {
  if (customSaving) return;
  customSaving = true;
  const quantKey = $("lbQuant").value;
  const value = $("lbCustom").value.trim();
  try {
    await api("/api/config/value", { scope: "custom", id: "custom_args", value, quant: quantKey });
  } catch { /* silently ignore save errors */ }
  customSaving = false;
}

async function showLog() {
  try { $("logText").textContent = (await api("/api/log")).log || "(log is empty)"; } catch { /* ignore */ }
}
