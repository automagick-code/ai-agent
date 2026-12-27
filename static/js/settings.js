// Settings page: models folder, llama-server path, max response tokens.
import { api, $ } from "./api.js";
import { showSpeed, hideSpeed } from "./speed.js";
import { showUpdates, hideUpdates } from "./updates.js";
import { panel as showLook } from "./look.js";
import { showBuilds, hideBuilds } from "./llama_builds.js";

export function init() { $("settingsForm").onsubmit = save; setupSlider(); }

export function onHide() { hideSpeed();
  hideBuilds(); hideUpdates(); }

export async function onShow() {
  showLook($("lookBox"));
  showSpeed($("speedBox"));
  showUpdates($("updatesBox"));
  showBuilds($("buildsBox"));
  try { paint(await api("/api/settings")); } catch (e) { $("settingsMsg").textContent = e.message; }
}

function paint(d) {
  $("setModels").value = d.settings.models_dir || "";
  $("setServer").value = d.settings.server_path || "";
  $("setModelsHint").textContent = `In use: ${d.effective.models_dir}`;
  $("setServerHint").textContent = d.effective.server_path
    ? `In use: ${d.effective.server_path}`
    : "Not found. Enter the full path to llama-server.exe.";
  const scale = d.settings.ui_scale || 120;
  $("uiSlider").value = scale;
  $("uiLabel").textContent = `${scale}%`;
}

async function save(e) {
  e.preventDefault();
  const msg = $("settingsMsg");
  try {
    paint(await api("/api/settings", { models_dir: $("setModels").value, server_path: $("setServer").value }));
    msg.textContent = "Saved.";
  } catch (err) {
    msg.textContent = err.message;
  }
}

let _saveTimer = null;
function setupSlider() {
  const slider = $("uiSlider");
  slider.oninput = () => {
    $("uiLabel").textContent = `${slider.value}%`;
  };
  slider.onchange = async () => {
    document.documentElement.style.setProperty("--zoom", slider.value / 100);
    clearTimeout(_saveTimer);
    _saveTimer = setTimeout(async () => {
      try {
        await api("/api/appearance", { ui_scale: parseInt(slider.value) });
      } catch (e) {
        // silently fail — slider already applied locally
      }
    }, 300);
  };
}
