// Settings page: models folder, llama-server path, max response tokens.
import { api, $ } from "./api.js";

export function init() { $("settingsForm").onsubmit = save; }

export async function onShow() {
  try { paint(await api("/api/settings")); } catch (e) { $("settingsMsg").textContent = e.message; }
}

function paint(d) {
  $("setModels").value = d.settings.models_dir || "";
  $("setServer").value = d.settings.server_path || "";
  $("setMax").value = d.settings.max_tokens;
  $("setModelsHint").textContent = `In use: ${d.effective.models_dir}`;
  $("setServerHint").textContent = d.effective.server_path
    ? `In use: ${d.effective.server_path}`
    : "Not found. Enter the full path to llama-server.exe.";
}

async function save(e) {
  e.preventDefault();
  const msg = $("settingsMsg");
  try {
    paint(await api("/api/settings", { models_dir: $("setModels").value, server_path: $("setServer").value, max_tokens: $("setMax").value }));
    msg.textContent = "Saved.";
  } catch (err) {
    msg.textContent = err.message;
  }
}
