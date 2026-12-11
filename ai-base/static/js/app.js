// Page shell: navigation, status bar, heartbeat. Each view module exports init/onShow/onState.
import { api, beaconClosed, fmt, $ } from "./api.js";
import * as models from "./models.js";
import * as chat from "./chat.js";
import * as settings from "./settings.js";
import * as modelSettings from "./model_settings.js";
import * as chatSettings from "./chat_settings.js";
import * as tools from "./tools.js";
import * as apiPage from "./api_page.js";

const views = { chat, models, settings, "model-settings": modelSettings, "chat-settings": chatSettings, tools, api: apiPage };
let state = null;
let lastSettingsView = "model-settings"; // where the gear goes back to
let currentViewName = null;

export function showView(name) {
  // Stop polling on the previous view
  if (currentViewName && views[currentViewName] && views[currentViewName].onHide) {
    views[currentViewName].onHide();
  }
  for (const n of Object.keys(views)) $(`view-${n}`).classList.toggle("hidden", n !== name);
  // The sidebar has two modes: chat, and settings (any page except chat).
  const inSettings = name !== "chat";
  if (inSettings) lastSettingsView = name;
  $("sideChat").classList.toggle("hidden", inSettings);
  $("sideSettings").classList.toggle("hidden", !inSettings);
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  currentViewName = name;
  views[name].onShow?.(state);
}

function paintTop(st) {
  const s = st.server;
  $("dot").className = "dot " + s.state;
  $("modelLabel").textContent = s.state === "idle" ? "No model loaded" : s.label || "Model";
  let parts = [];
  if (s.ctx != null) parts.push(`context ${fmt(s.ctx)}`);
  if (s.gpu_layers != null) parts.push(`GPU layers ${s.gpu_layers}`);
  $("statusMsg").textContent = s.state === "ready" ? parts.join(" · ")
    : s.state === "idle" ? (st.server_found ? "" : "llama-server not found. Set it under the gear, then App.") : s.message;
}

let misses = 0; // one slow or dropped check is not a stopped app

async function poll() {
  try {
    state = await api("/api/state");
    paintTop(state);
    Object.values(views).forEach((v) => v.onState?.(state));
    misses = 0;
    $("offline").classList.add("hidden");
  } catch {
    if (++misses >= 5) $("offline").classList.remove("hidden");
  }
}

async function quit() {
  if (!confirm("Stop the model and close the app?")) return;
  await api("/api/quit", {}).catch(() => {});
  $("offline").classList.remove("hidden");
}

Object.values(views).forEach((v) => v.init?.(showView));
document.querySelectorAll(".nav-item").forEach((b) => (b.onclick = () => showView(b.dataset.view)));
// Apply saved zoom on first load.
api("/api/settings").then((d) => {
  document.documentElement.style.setProperty("--zoom", (d.settings.ui_scale || 120) / 100);
}).catch(() => {});
$("newChat").onclick = () => { showView("chat"); chat.newChat(); };
$("gearBtn").onclick = () => showView($("sideChat").classList.contains("hidden") ? "chat" : lastSettingsView);
$("quitBtn").onclick = quit;
window.addEventListener("pagehide", beaconClosed);
setInterval(() => api("/api/ping").catch(() => {}), 4000);
setInterval(poll, 1000);
api("/api/ping").catch(() => {});
poll();
