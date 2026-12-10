// Chat page. Conversations live in this browser's localStorage (guarded; the page works without it).
import { sse, h, $ } from "./api.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";
import * as modelSettings from "./model_settings.js";
import { initLlama, refreshMode, llamaState } from "./llama_view.js";

const KEY = "local-agent-chats-v1";
let chats = loadChats();
let activeId = chats[0]?.id || null;
let busy = false;
let abort = null;
let ready = false;
let nav = null;
let currentServerState = { server: { key: "", state: "idle" } };

function loadChats() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
function saveChats() { try { localStorage.setItem(KEY, JSON.stringify(chats.slice(0, 50))); } catch { /* storage unavailable */ } }
const active = () => chats.find((c) => c.id === activeId);

export function init(showView) {
  nav = showView;
  initLlama(showView);
  $("composer").onsubmit = (e) => { e.preventDefault(); busy ? abort?.abort() : send(); };
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); }
  });
  $("input").addEventListener("input", () => {
    $("input").style.height = "auto";
    $("input").style.height = Math.min($("input").scrollHeight, 200) + "px";
  });
  $("portChip").addEventListener("click", async () => {
    try { const r = await fetch("/api/log"); const t = await r.text(); $("logText").textContent = t; $("logDialog").showModal(); } catch {}
  });
  // Model pill: open/close dropdown with installed quants
  $("modelPill").addEventListener("click", (e) => { e.stopPropagation(); toggleModelDropdown(); });
  document.addEventListener("click", (e) => {
    if ($("modelPill") && !$("modelPill").contains(e.target)) closeModelDropdown();
  });
  renderList();
  renderMessages();
  paintControls();
}

export function onShow() { $("input").focus(); refreshMode(); }
export function onState(s) {
  ready = s.server.state === "ready";
  currentServerState = s;
  paintControls(s);
  llamaState(s);
}

export function newChat() {
  if (!(active() && !active().messages.length)) {
    const c = { id: String(Date.now()), title: "New chat", messages: [] };
    chats.unshift(c);
    activeId = c.id;
    saveChats();
  }
  renderList();
  renderMessages();
  $("input").focus();
}

function paintControls(s) {
  if (busy) {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M5 5h14v14H5z"/></svg>';
  } else {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>';
  }
  $("sendBtn").disabled = !busy && !ready;
  $("chatHint").textContent = ready || busy ? "" : "Press play on a model (gear, then Model Hub) to start chatting.";
  // port chip: show when server has a port (connected), hide when idle
  const chip = $("portChip");
  if (s && s.server && s.server.port) { chip.classList.remove("hidden"); $("portNum").textContent = s.server.port; }
  else { chip.classList.add("hidden"); }
  // context info
  if (s && s.server && s.server.ctx) { $("ctxInfo").textContent = "– / " + s.server.ctx; }
  // model pill
  const pill = $("modelPill");
  if (s && s.server && s.server.label) { pill.textContent = "Model : " + s.server.label; pill.classList.remove("hidden"); }
  else { pill.textContent = "No model"; }
}

function renderList() {
  $("chatList").replaceChildren(...chats.map((c) => h("div", { class: "chat-item" + (c.id === activeId ? " active" : "") },
    h("button", { class: "title", onclick: () => { activeId = c.id; renderList(); renderMessages(); nav?.showView("chat"); } }, c.title),
    h("button", { class: "del", title: "Delete chat", onclick: () => deleteChat(c.id) }, "✕"))));
}

function deleteChat(id) {
  chats = chats.filter((c) => c.id !== id);
  if (activeId === id) activeId = chats[0]?.id || null;
  saveChats();
  renderList();
  renderMessages();
}

function node(m) {
  const body = [];
  if (m.reasoning) body.push(h("details", { class: "think", open: !m.content && !m.error }, h("summary", {}, "Thinking"), h("div", { class: "think-text" }, m.reasoning)));
  if (m.content) body.push(h("div", { class: "text" }, m.content));
  if (m.error) body.push(h("div", { class: "error" }, m.error));
  if (!body.length) body.push(h("div", { class: "muted" }, "…"));
  return h("div", { class: "msg " + m.role }, h("div", { class: "role" }, m.role === "user" ? "You" : "Model"), body);
}

function renderMessages() {
  const box = $("messages");
  const c = active();
  if (!c || !c.messages.length) {
    box.replaceChildren(h("div", { class: "empty-chat" }, h("div", { class: "big" }, "How can I help?"),
      h("div", {}, ready ? "Type a message below." : "Load a model first, then start typing.")));
    return;
  }
  box.replaceChildren(...c.messages.map(node));
  box.scrollTop = box.scrollHeight;
}

async function send() {
  const text = $("input").value.trim();
  if (!text || !ready) return;
  if (!active()) newChat();
  const c = active();
  c.messages.push({ role: "user", content: text });
  if (c.title === "New chat") c.title = text.slice(0, 40);
  const reply = { role: "assistant", content: "", reasoning: "" };
  c.messages.push(reply);
  $("input").value = "";
  $("input").style.height = "auto";
  renderList();
  renderMessages();
  busy = true;
  abort = new AbortController();
  paintControls();
  const history = c.messages.slice(0, -1).map(({ role, content }) => ({ role, content }));
  let live = $("messages").lastElementChild;
  const repaint = () => {
    const fresh = node(reply);
    live.replaceWith(fresh);
    live = fresh;
    $("messages").scrollTop = $("messages").scrollHeight;
  };
  try {
    for await (const ev of sse("/api/chat", { messages: history }, abort.signal)) {
      if (ev.type === "reasoning") reply.reasoning += ev.text;
      else if (ev.type === "content") reply.content += ev.text;
      else if (ev.type === "error") reply.error = ev.message;
      repaint();
    }
  } catch (e) {
    if (e.name !== "AbortError") reply.error = e.message;
  } finally {
    busy = false;
    abort = null;
    if (!reply.content && !reply.reasoning && !reply.error) reply.content = "(no reply)";
    saveChats();
    repaint();
    paintControls();
  }
}

// ── Model dropdown on #modelPill ─────────────────────────────────────

let modelDropdownOpen = false;

function closeModelDropdown() {
  const dd = $("modelDropdown");
  if (dd) dd.remove();
  modelDropdownOpen = false;
}

async function toggleModelDropdown() {
  if (modelDropdownOpen) { closeModelDropdown(); return; }
  openModelDropdown();
}

async function openModelDropdown() {
  const existing = $("modelDropdown");
  if (existing) existing.remove();

  let scan;
  try {
    scan = await fetch("/api/models", { headers: { "X-Token": document.querySelector('meta[name="token"]')?.content || "" } });
    if (!scan.ok) return;
    scan = await scan.json();
    if (!scan.models?.length) return;
  } catch { return; }

  const pill = $("modelPill");
  const rect = pill.getBoundingClientRect();

  // Collect all quants from all models
  const quants = [];
  scan.models.forEach((m) => {
    m.quants.forEach((q) => {
      const key = q.key;
      const label = `${m.name}:${q.quant}`;
      const loaded = currentServerState.server?.key === key && currentServerState.server?.state !== "idle";
      quants.push({ model: m, quant: q, key, label, loaded });
    });
  });
  quants.sort((a, b) => a.label.localeCompare(b.label));

  // Build rows
  const items = [];
  for (const q of quants) {
    const rowCls = "model-dd-item" + (q.loaded ? " running" : "");
    const btnState = q.loaded ? currentServerState.server.state : "idle";
    const playBtn = playButton({
      state: btnState,
      onPlay: () => loadQuant(q.model, q.quant).catch(() => {}),
      onStop: () => stopModel().catch(() => {}),
      disabled: false,
      title: q.label
    });

    const gearBtn = h("button", { class: "model-dd-gear", type: "button", title: "Settings for " + q.label,
      onclick: (e) => { e.stopPropagation(); closeModelDropdown(); modelSettings.select(q.key); nav?.showView("model-settings"); } },
      h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", style: "width:12px;height:12px" },
        h("circle", { cx: "12", cy: "12", r: "3" }),
        h("path", { d: "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" })
      )
    );

    items.push(h("div", { class: rowCls },
      h("span", { class: "model-dd-label" }, q.label),
      playBtn, gearBtn
    ));
  }

  const dd = document.createElement("div");
  dd.id = "modelDropdown";
  dd.classList.add("model-dd");
  dd.append(...items);

  // Position above the pill, right-aligned with it
  dd.style.position = "fixed";
  dd.style.top = Math.max(4, rect.top - dd.offsetHeight - 4) + "px";
  dd.style.right = (window.innerWidth - rect.right) + "px";
  dd.style.zIndex = "1000";

  document.body.appendChild(dd);
  modelDropdownOpen = true;
}
