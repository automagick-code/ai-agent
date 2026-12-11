// Chat settings: the system prompt. Roles come later (only "Default" for now).
import { api, $ } from "./api.js";

export function init() {
  $("promptSave").onclick = async () => {
    try {
      await api("/api/prompt", { quant: "", text: $("promptText").value });
      say("Saved.");
    } catch (e) { say(e.message); }
  };
}

export async function onShow() {
  try {
    $("promptText").value = (await api("/api/prompt?quant=")).text;
    say("");
  } catch (e) { say(e.message); }
}

function say(text) { $("promptStatus").textContent = text; }
