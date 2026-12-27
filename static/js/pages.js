// The small pages of the settings: Appearance, Speed and versions, Storage, Keys. What stands on them is drawn elsewhere.
import { api, $ } from "./api.js";
import { panel as showLook } from "./look.js";
import { showKeys } from "./keys.js";
import { showPasswords } from "./passwords.js";
import { showRoles } from "./roles.js";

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

export const keys = { onShow: () => showKeys(document.querySelector("#view-keys .page")) };
export const best = { onShow: () => showRoles(document.querySelector("#view-best .page")) };
export const passwords = { onShow: () => showPasswords(document.querySelector("#view-passwords .page")) };
