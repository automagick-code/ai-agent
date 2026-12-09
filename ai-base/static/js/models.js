// Models page: scanned models with their quants.
import { api, h, fmt, $ } from "./api.js";
import * as modelSettings from "./model_settings.js";

let scan = null;
let st = null;

export function init(showView) {
  $("rescan").onclick = () => refresh(true);
  $("logRefresh").onclick = showLog;
  $("logBox").addEventListener("toggle", () => $("logBox").open && showLog());
}

export function onShow() {
  refresh(false);
}

export function onState(s) {
  const changed = !st || st.server.key !== s.server.key || st.server.state !== s.server.state;
  st = s;
  if (scan && changed) render();
  if ($("logBox").open && s.server.state === "starting") showLog();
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
      : h("button", { class: "btn small primary", onclick: () => { modelSettings.select(q.key); showView("model-settings"); } }, "Load"));
}

async function doStop() {
  try { await api("/api/stop", {}); } catch { /* ignore */ }
}

async function showLog() {
  try { $("logText").textContent = (await api("/api/log")).log || "(log is empty)"; } catch { /* ignore */ }
}
