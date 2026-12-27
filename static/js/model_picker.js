// The model list that opens from the model name under the message box.
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";
import * as modelSettings from "./model_settings.js";

let server = { state: "idle", key: "" };
let nav = null;
let open = null; // {box, anchor}

export function initPicker(showView) {
  nav = showView;
  $("modelPill").onclick = (e) => { e.stopPropagation(); toggle($("modelPill"), true); };
  document.addEventListener("click", (e) => { if (open && !open.box.contains(e.target)) close(); });
}

export function pickerState(s) {
  const changed = s.server.state !== server.state || s.server.key !== server.key;
  server = s.server;
  if (open && changed) close();
}

function close() { open?.box.remove(); open = null; }

async function toggle(anchor, upward) {
  const same = open?.anchor === anchor;
  close();
  if (same) return;
  let models = [];
  try { models = (await api("/api/models")).models; } catch { return; }
  const rows = models.flatMap((m) => m.quants.map((q) => row(m, q)));
  const box = h("div", { class: "model-dd" }, rows.length ? rows : h("div", { class: "muted small" }, "No models found."));
  box.onclick = (e) => e.stopPropagation();
  document.body.append(box);
  const zoom = Number(getComputedStyle(document.body).zoom) || 1;
  const r = anchor.getBoundingClientRect();
  if (upward) {
    box.style.bottom = (window.innerHeight - r.top) / zoom + 4 + "px";
    // its right edge under the name's right edge, moved over when the window is too small for that
    const room = window.innerWidth / zoom - box.offsetWidth - 4;
    box.style.right = Math.max(4, Math.min((window.innerWidth - r.right) / zoom, room)) + "px";
  } else {
    box.style.top = r.bottom / zoom + 4 + "px";
    box.style.left = r.left / zoom + "px";
  }
  open = { box, anchor };
}

function row(model, quant) {
  const mine = server.key === quant.key && server.state !== "idle";
  const run = (action) => { close(); action().catch((e) => ask(e.message, "OK")); };
  return h("div", { class: "model-dd-item" + (mine ? " running" : "") },
    h("span", { class: "model-dd-label" }, `${model.name}:${quant.quant}`),
    playButton({ state: mine ? server.state : "idle",
      onPlay: () => run(() => loadQuant(model, quant)), onStop: () => run(stopModel) }),
    h("button", { class: "model-dd-gear", type: "button", title: "Settings",
      onclick: () => { close(); modelSettings.select(quant.key); nav("model-settings"); } }, "⚙"));
}
