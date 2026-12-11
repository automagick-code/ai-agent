// llama.cpp chat view: prompt strip, iframe toggling, mode switching.
import { api, $ } from "./api.js";

let lastServerState = null;
let lastLlamaSrc = null; // tracks key|port|prompt to avoid reload loops

export function initLlama(showView) {
  $("promptEdit").onclick = () => showView("chat-settings");
}

export async function refreshMode() {
  try {
    const opts = await api("/api/chat-options");
    let promptText = "";
    const label = lastServerState?.server.label || "";
    if (opts.chat_mode === "llama") promptText = (await api("/api/prompt?quant=llama")).text || "";
    paint(opts.chat_mode, label, promptText);
  } catch { /* ignore — will retry on next state */ }
}

export function llamaState(state) {
  const s = state?.server || {};
  const changed = !lastServerState || lastServerState.server.key !== s.key ||
    lastServerState.server.port !== s.port || lastServerState.server.state !== s.state;
  lastServerState = state;
  if (changed) refreshMode();
}

function paint(chatMode, label, promptText) {
  $("promptWho").textContent = chatMode === "llama" ? "System prompt: llama.cpp" : "System prompt: Default";

  // Toggle llama class
  const viewChat = $("view-chat");
  viewChat.classList.toggle("llama", chatMode === "llama");
  document.body.classList.toggle("llama", chatMode === "llama");

  const frame = $("llamaFrame");
  const server = lastServerState?.server || {};

  if (chatMode === "llama" && server.state === "ready" && server.key) {
    // Only set src when key|port|prompt text differs from last time
    const srcKey = `${server.key}|${server.port}|${promptText}`;
    if (srcKey !== lastLlamaSrc) {
      api("/api/llamachat").then((data) => {
        frame.src = data.url;
        frame.classList.remove("hidden");
        lastLlamaSrc = srcKey;
      }).catch(() => {});
    }
  } else if (chatMode === "llama" && server.state !== "idle") {
    // llama mode but not ready
    frame.classList.add("hidden");
    frame.src = "about:blank";
    lastLlamaSrc = null;
  } else {
    // Not llama mode or idle
    frame.classList.add("hidden");
    frame.src = "about:blank";
    lastLlamaSrc = null;
  }

  // chatHint: show hint in llama mode when not ready
  const chatHint = $("chatHint");
  if (chatMode === "llama" && server.state !== "ready") {
    chatHint.textContent = server.state === "idle" ? "Choose a model below and press play." : "";
  } else {
    chatHint.textContent = "";
  }
}
