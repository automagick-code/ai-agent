// Models page: scanned models with their quants, and the load dialog.
import { api, h, fmt, $ } from "./api.js";

let scan = null;
let st = null;
let target = null; // {model, quant} currently open in the load dialog

export function init() {
  $("rescan").onclick = () => refresh(true);
  $("logRefresh").onclick = showLog;
  $("logBox").addEventListener("toggle", () => $("logBox").open && showLog());
  $("loadCancel").onclick = () => $("loadDialog").close();
  $("loadForm").onsubmit = submitLoad;
}

export function onShow() { refresh(false); }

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
      ? h("button", { class: "btn small", onclick: () => api("/api/stop", {}) }, "Unload")
      : h("button", { class: "btn small primary", onclick: () => openLoad(m, q) }, "Load"));
}

function openLoad(m, q) {
  target = { m, q };
  const last = (scan.last_loads || {})[q.key] || {};
  const max = m.info && m.info.context_length;
  $("loadTitle").textContent = `Load ${m.name} · ${q.quant}`;
  $("loadCtx").value = last.ctx || Math.min(8192, max || 8192);
  $("loadCtxHint").textContent = max ? `This model supports up to ${fmt(max)} tokens. More context uses more memory.` : "More context uses more memory.";
  $("loadNgl").value = last.gpu_layers ?? 99;
  $("visionRow").classList.toggle("hidden", !q.mmproj);
  $("loadVision").checked = !!last.use_mmproj;
  $("loadExtra").value = last.extra || "";
  $("loadError").classList.add("hidden");
  $("loadDialog").showModal();
}

async function submitLoad(e) {
  e.preventDefault();
  try {
    await api("/api/load", { model_key: target.q.key, ctx: $("loadCtx").value, gpu_layers: $("loadNgl").value,
      use_mmproj: $("loadVision").checked, extra: $("loadExtra").value });
    $("loadDialog").close();
    $("logBox").open = true;
  } catch (err) {
    $("loadError").textContent = err.message;
    $("loadError").classList.remove("hidden");
  }
}

async function showLog() {
  try { $("logText").textContent = (await api("/api/log")).log || "(log is empty)"; } catch { /* ignore */ }
}
