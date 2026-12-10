// llama.cpp chat view: prompt strip, iframe toggling, mode switching.
import { api, $ } from "./api.js";

let lastServerState = null;
let lastLlamaSrc = null; // tracks key|port|prompt to avoid reload loops

export function initLlama(showView) {
  $("#promptEdit").onclick = () => showView("chat-settings");
}

export async function refreshMode() {
  try {
    const opts = await api("/api/chat-options");
    let promptText = "";
    let label = "default";
    if (opts.chat_mode === "llama" && lastServerState?.server.state === "ready") {
      const key = lastServerState.server.key || "";
      if (key) {
        try {
          const p = await api("/api/prompt?quant=" + encodeURIComponent(key));
          promptText = p.text || "";
          const opt = $("#promptQuant")?.querySelector(`option[value="${key}"]`);
          label = opt ? opt.textContent : key;
        } catch {}
      }
    }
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
  // Prompt strip text
  const who = $("#promptWho");
  if (!label || label === "default") {
    who.textContent = "System prompt: default";
  } else if (promptText) {
    who.textContent = `${label}: own system prompt`;
  } else {
    who.textContent = `${label}: default system prompt`;
  }

  // Toggle llama class
  const viewChat = $("#view-chat");
  viewChat.classList.toggle("llama", chatMode === "llama");
  document.body.classList.toggle("llama", chatMode === "llama");

  const frame = $("#llamaFrame");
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
  const chatHint = $("#chatHint");
  if (chatMode === "llama" && server.state !== "ready") {
    chatHint.textContent = server.state === "idle" ? "Choose a model below and press play." : "";
  } else {
    chatHint.textContent = "";
  }
}
