// The small pages of the settings: Appearance, Speed and versions, Storage, Keys. What stands on them is drawn elsewhere.
import { api, $ } from "./api.js";
import { panel as showLook } from "./look.js";
import { showSpeed, hideSpeed } from "./speed.js";
import { showBuilds, hideBuilds } from "./llama_builds.js";
import { showKeys } from "./keys.js";
import { showPasswords } from "./passwords.js";
import { showBest } from "./best.js";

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

export const look = {
  init: setupSlider,
  async onShow() {
    showLook($("lookBox"));
    const scale = (await api("/api/settings").catch(() => ({ settings: {} }))).settings.ui_scale || 120;
    $("uiSlider").value = scale;
    $("uiLabel").textContent = `${scale}%`;
  },
};

function paint(d) {
  $("setModels").value = d.settings.models_dir || "";
  $("setServer").value = d.settings.server_path || "";
  $("setModelsHint").textContent = `In use: ${d.effective.models_dir}`;
  $("setServerHint").textContent = d.effective.server_path ? `In use: ${d.effective.server_path}` : "Not found. Enter the full path to llama-server.exe.";
}
export const engine = {
  init() {
    $("settingsForm").onsubmit = async (e) => {
      e.preventDefault();
      try { paint(await api("/api/settings", { models_dir: $("setModels").value, server_path: $("setServer").value })); $("settingsMsg").textContent = "Saved."; } catch (err) { $("settingsMsg").textContent = err.message; }
    };
  },
  onHide() { hideSpeed(); hideBuilds(); },
  onShow() { showSpeed($("speedBox")); showBuilds($("buildsBox")); api("/api/settings").then(paint).catch((e) => { $("settingsMsg").textContent = e.message; }); },
};

export const keys = { onShow: () => showKeys(document.querySelector("#view-keys .page")) };
export const best = { onShow: () => showBest(document.querySelector("#view-best .page")) };
export const passwords = { onShow: () => showPasswords(document.querySelector("#view-passwords .page")) };
