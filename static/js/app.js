// Page shell: navigation, status bar, heartbeat. Each view module exports init/onShow/onState.
import { start as startLook } from "./look.js";
import * as notes from "./notes.js";
import { api, beaconClosed, fmt, h, $ } from "./api.js";
import * as models from "./models.js";
import * as chat from "./chat.js";
import * as settings from "./settings.js";
import * as modelSettings from "./model_settings.js";
import * as chatSettings from "./chat_settings.js";
import * as tools from "./tools.js";
import * as outside from "./outside.js";
import * as apiPage from "./api_page.js";
import * as bars from "./bars.js";
import { startLine } from "./updates.js";
import * as nav from "./nav.js";
import { look, engine, keys, best, passwords } from "./pages.js";

const views = { chat, models, settings, look, engine, keys, best, passwords, "model-settings": modelSettings, "chat-settings": chatSettings, tools, notes, outside };
let state = null;
let lastSettings = ["settings"]; // where the gear goes back to
let currentViewName = null;

export function showView(name, sub) {
  // Stop polling on the previous view
  if (currentViewName && views[currentViewName] && views[currentViewName].onHide) {
    views[currentViewName].onHide();
  }
  for (const n of Object.keys(views)) $(`view-${n}`).classList.toggle("hidden", n !== name);
  // The sidebar has two modes: chat, and settings (any page except chat).
  const inSettings = name !== "chat";
  if (inSettings && sub !== "find") lastSettings = [name, sub];
  $("sideChat").classList.toggle("hidden", inSettings);
  $("sideSettings").classList.toggle("hidden", !inSettings);
  document.querySelectorAll(".nav-item[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  nav.paint(name, sub);
  currentViewName = name;
  $("statusMsg").classList.toggle("hidden", name === "chat");   // loading messages: settings pages only
  views[name].onShow?.(state, sub);
}

let restarting = false;
function paintTop(st) {
  const s = st.server;
  if (restarting) return;
  $("statusMsg").classList.toggle("hidden", (currentViewName || "chat") === "chat");   // settings pages only
  $("statusMsg").textContent = s.state === "ready" ? (s.message.includes(" · ") ? s.message : "")
    : s.state === "idle" ? (st.server_found ? "" : "llama-server not found. Set it under the gear: Models, Speed and versions.") : s.message;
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
    if (++misses >= 5) {
      $("offline").classList.remove("hidden");
      // 12-20: after a restart from the bench inbox the app is back with a new token; this window kept the old one and said "stopped".
      // If the page answers again, reload it (new token), so the window follows the app.
      try { if (!quitting && (await fetch("/", { cache: "no-store" })).ok) return location.reload(); } catch { /* still down */ }
    }
  }
}

let quitting = false; // the user stopped it: do not follow a new copy

async function quit() {
  if (!confirm("Stop the model and close the app?")) return;
  quitting = true;
  await api("/api/quit", {}).catch(() => {});
  $("offline").classList.remove("hidden");
}

async function restart() {
  if (!confirm("Restart the app? The model will reload.")) return;
  await api("/api/restart", {}).catch(() => {});
  restarting = true;
  $("statusMsg").classList.remove("hidden");
  $("statusMsg").textContent = "Restarting…";
  const wait = () => new Promise((done) => setTimeout(done, 1000));
  await wait(); await wait();
  for (let i = 0; i < 60; i++) {
    try { if ((await fetch("/", { cache: "no-store" })).ok) return location.reload(); } catch { /* not up yet */ }
    await wait();
  }
  $("statusMsg").textContent = "If no new window opened, start the app again.";
}

bars.init();
nav.init(showView);
Object.values(views).forEach((v) => v.init?.(showView));

async function hardware() {
  if (document.hidden) return;
  let d;
  try { d = await api("/api/hardware"); } catch { return; }
  const part = (label, value, about) => h("span", { title: about }, label, " ", h("b", {}, value));
  $("hwNow").replaceChildren(...[d.gpu && part("GPU", d.gpu.load == null ? "–" : d.gpu.load + "%", "How busy the graphics card is"), d.gpu && part("VRAM", `${d.gpu.used}/${d.gpu.total}`, "Memory of the graphics card, in GB"),
    d.cpu != null && part("CPU", d.cpu + "%", "How busy the processor is"), d.ram && part("RAM", `${d.ram.used}/${d.ram.total}`, "Main memory, in GB")].filter(Boolean));
}
hardware();
setInterval(hardware, 3000);
apiPage.init();
startLine();
document.querySelectorAll(".nav-item[data-view]").forEach((b) => (b.onclick = () => showView(b.dataset.view)));
// Apply saved zoom on first load.
const saved = api("/api/settings");
saved.then((d) => document.documentElement.style.setProperty("--zoom", (d.settings.ui_scale || 120) / 100)).catch(() => {});
startLook(saved).catch(() => {});
$("newChat").onclick = () => { showView("chat"); chat.newChat(); };
$("gearBtn").onclick = () => $("sideChat").classList.contains("hidden") ? showView("chat") : showView(...lastSettings);
$("quitBtn").onclick = quit;
$("restartBtn").onclick = restart;
window.addEventListener("pagehide", beaconClosed);
setInterval(() => api("/api/ping").catch(() => {}), 4000);
setInterval(poll, 1000);
setInterval(() => chat.news(), 10000);
chat.news();
api("/api/ping").catch(() => {});
poll();
