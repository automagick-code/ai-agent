// Chat settings: which chat window to use, and its system prompt.
// The Agent chat will get roles later (only "Default" for now). The llama.cpp chat has one prompt for everything.
import { api, $ } from "./api.js";

let mode = "agent";
const key = () => (mode === "llama" ? "llama" : "");

export function init() {
  document.querySelectorAll("#chatModePills .pill").forEach((btn) => (btn.onclick = async () => {
    try {
      await api("/api/chat-options", { chat_mode: btn.dataset.mode });
      await onShow();
    } catch (e) { say(e.message); }
  }));
  $("promptSave").onclick = async () => {
    try {
      await api("/api/prompt", { quant: key(), text: $("promptText").value });
      say("Saved.");
    } catch (e) { say(e.message); }
  };
}

export async function onShow() {
  try {
    mode = (await api("/api/chat-options")).chat_mode;
    document.querySelectorAll("#chatModePills .pill").forEach((b) => b.classList.toggle("selected", b.dataset.mode === mode));
    $("promptRole").classList.toggle("hidden", mode === "llama");
    $("promptText").value = (await api("/api/prompt?quant=" + key())).text;
    say("");
  } catch (e) { say(e.message); }
}

function say(text) { $("promptStatus").textContent = text; }
