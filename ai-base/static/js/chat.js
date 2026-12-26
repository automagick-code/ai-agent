// Chat page. Conversations live in the server, with localStorage as a fallback.
import { api, sse, h, $ } from "./api.js";
import { initPicker, pickerState } from "./model_picker.js";
import { toHistory } from "./history.js";
import { message, take } from "./reply.js";
import { follow } from "./follow.js";
import * as meter from "./ctxmeter.js";
import * as plan from "./plan_panel.js";
import * as project from "./project_pick.js";
import * as voice from "./voice.js";

const KEY = "local-agent-chats-v1";
let chats = [];
let activeId = null;
let busy = false;
let steer = null;             // while busy: sends a note to the working model
let abort = null;
let ready = false;
let nav = null;
let stick = null;            // keeps the chat at its end (follow.js)
let open = null;             // { chat, reply, view } of the reply being written
let usage = null; // {used, ctx} from the last reply
let currentServerState = { server: { key: "", state: "idle" } };

function loadChats() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}

async function saveChats() {
  // Trim if server would refuse (> 1.5 MB)
  let data = JSON.stringify(chats.slice(0, 30));
  while (data.length > 1_500_000 && chats.length > 1) {
    chats.pop();
    data = JSON.stringify(chats);
  }
  try { localStorage.setItem(KEY, JSON.stringify(chats)); } catch { /* */ }
  try { await api("/api/chats", { chats: chats }); } catch { /* server save optional */ }
}
const active = () => chats.find((c) => c.id === activeId);

export async function init(showView) {
  nav = showView;
  stick = follow($("messages"));
  plan.speaks(say);
  voice.init((text, now) => {
    const box = $("input"), before = box.value.trimEnd();
    box.value = before ? `${before} ${text}` : text;
    box.dispatchEvent(new Event("input"));
    box.focus();
    if (now && ready) $("composer").requestSubmit();
  }, (text) => { $("chatHint").textContent = text; });
  project.init(chatId, () => { renderMessages(); }, say);
  $("messages").tabIndex = 0;          // so the arrow keys work in it
  // while the model works: text in the box is sent to it; an empty box makes the button Stop
  $("composer").onsubmit = (e) => { e.preventDefault(); if (!busy) send(); else if ($("input").value.trim()) steer?.(); else abort?.abort(); };
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!busy || $("input").value.trim()) $("composer").requestSubmit(); }
  });
  $("input").addEventListener("input", () => {
    if (busy) paintControls(currentServerState);
    fitInput();
  });
  $("portChip").addEventListener("click", async () => {
    try { $("chatLogText").textContent = (await api("/api/log")).log || "(log is empty)"; $("logDialog").showModal(); } catch {}
  });
  // Load chats from server; fall back to localStorage once
  try {
    const srv = await api("/api/chats");
    chats = Array.isArray(srv.chats) && srv.chats.length ? srv.chats : loadChats();
  } catch {
    chats = loadChats();
  }
  activeId = chats[0]?.id || null;
  initPicker(showView);
  renderList();
  renderMessages();
  paintControls();
}

export function onShow() { $("input").focus(); }
export function onState(s) {
  ready = s.server.state === "ready";
  currentServerState = s;
  paintControls(s);
  pickerState(s);
}

export const chatId = () => activeId || "";

export function newChat() {
  usage = null;
  meter.set(null, currentServerState.server?.ctx);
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

/** What timers brought (core/timers.py): it goes into the chat it came from, or into one called "Timers". */
let had = [];
export async function news() {
  if (busy) return;                     // the list is redrawn when something comes: not in the middle of a reply
  let got = [];
  try { got = (await api("/api/timers/news", { had })).news || []; had = []; } catch { return; }
  if (!got.length || busy) return;
  for (const n of got) {
    let c = chats.find((x) => x.id === n.chat) || chats.find((x) => x.id === "timers");
    if (!c) { c = { id: "timers", title: "Timers", messages: [] }; chats.unshift(c); activeId ||= c.id; }
    if (!c.messages.some((m) => m.news === n.id))
      c.messages.push({ role: "assistant", content: n.text, parts: [{ kind: "text", text: n.text }], time: n.at * 1000, done: n.at * 1000, news: n.id });
    had.push(n.id);
  }
  await saveChats();
  renderList();
  renderMessages();
}

/** From another page: a new chat with this message. false = it is only typed in (no model is ready, or one is working). */
export function start(text) {
  nav?.("chat");
  if (busy) { $("input").value = text; fitInput(); return false; }
  newChat();
  $("input").value = text;
  fitInput();
  if (!ready) return false;
  send();
  return true;
}

function paintControls(s) {
  if (busy && !$("input").value.trim()) {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M5 5h14v14H5z"/></svg>';
  } else {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>';
  }
  $("sendBtn").disabled = !busy && !ready;
  $("chatHint").textContent = ready || busy ? "" : "Choose a model and press play to start chatting.";
  // port chip: show when server has a port (connected), hide when idle
  const chip = $("portChip");
  if (s && s.server && s.server.port) { chip.classList.remove("hidden"); $("portNum").textContent = s.server.port; }
  else { chip.classList.add("hidden"); }
  // context ring (right panel)
  if (s?.server && !usage) meter.set(null, s.server.ctx);
  // model pill: name, and a dot that is green when the model is ready
  if (s && s.server) {
    const st = s.server.state;
    $("modelName").textContent = (s.server.label || "Choose model") + " ▴";
    $("modelDot").className = "dot " + (st === "ready" ? "ready" : st === "starting" ? "starting" : "down");
    $("modelPill").title = st === "ready" ? "Model loaded and ready" : st === "starting" ? "Model is loading…" : "No model loaded";
  }
}

function showUsage(ev) {
  usage = ev;
  meter.set(ev.used, ev.ctx);
}

// The message box grows as you type (up to 200px) and the chat moves up with it,
// so a word that wraps to a new line never ends up hidden.
function fitInput() {
  const input = $("input");
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 200) + "px";
  if (input.selectionEnd === input.value.length) input.scrollTop = input.scrollHeight;
  stick.added();
}

function renderList() {
  $("chatList").replaceChildren(...chats.map((c) => h("div", { class: "chat-item" + (c.id === activeId ? " active" : "") },
    h("button", { class: "title", onclick: () => { activeId = c.id; renderList(); renderMessages(); nav?.("chat"); } }, c.title),
    h("button", { class: "del", title: "Delete chat", onclick: () => deleteChat(c.id) }, "✕"))));
}

function deleteChat(id) {
  chats = chats.filter((c) => c.id !== id);
  if (activeId === id) activeId = chats[0]?.id || null;
  saveChats();
  renderList();
  renderMessages();
}

// Under a reply that changed files: which ones, and a link that puts them back (and forth).
function changedLine(m) {
  const n = m.changed.files.length;
  const names = m.changed.files.map((f) => f.split(/[\\/]/).pop());
  const line = h("div", { class: "changed-line", title: m.changed.files.join("\n") });
  const flip = async () => {
    const chat = chats.find((c) => c.messages.includes(m));
    try {
      const out = await api("/api/undo", { chat: chat?.id || "", id: m.changed.id, back: !m.undone });
      m.undone = out.undone;
      m.undoNote = out.left.join("; ");
    } catch (e) { m.undoNote = e.message; }
    saveChats();
    line.replaceWith(changedLine(m));
  };
  line.append(`${m.undone ? "Undone" : "Changed"} ${n} file${n === 1 ? "" : "s"}: ${names.slice(0, 4).join(", ")}${n > 4 ? "…" : ""} `,
    m.done ? h("button", { type: "button", class: "link", onclick: flip }, m.undone ? "Put back" : "Undo") : "");
  if (m.undoNote) line.append(h("div", { class: "warn" }, m.undoNote));
  return line;
}

function askCard(m) {
  const reply = async (ok) => {
    const id = m.ask.id;
    delete m.ask;
    try { await api("/api/agent/approve", { id, ok }); } catch (e) { m.error = e.message; }
  };
  const card = h("div", { class: "ask-card" }, h("b", {}, m.ask.summary), h("pre", {}, m.ask.detail),
    h("button", { type: "button", class: "btn primary small", onclick: () => { card.remove(); reply(true); } }, "Allow"),
    h("button", { type: "button", class: "btn small", onclick: () => { card.remove(); reply(false); } }, "Deny"));
  return card;
}

const extra = { ask: askCard, changed: changedLine };

const showPlan = () => plan.show(chatId(), busy && open?.chat === activeId);   // the panel beside the chat

function renderMessages() {
  showPlan();
  project.show(chatId());
  const box = $("messages");
  const c = active();
  if (!c || !c.messages.length) {
    box.replaceChildren(h("div", { class: "empty-chat" }, h("div", { class: "big" }, "How can I help?"),
      h("div", {}, ready ? "Type a message below." : "Load a model first, then start typing."), project.jobs()));
    return;
  }
  // the reply that is being written keeps its element, also when you look at another chat in between
  box.replaceChildren(...c.messages.map((m) => (m === open?.reply ? open.view.el : message(m, extra).el)));
  stick.jump();
}

// What is happening right now, under the chat. Counts up so a silent wait is visible.
let doing = "", since = 0, ticker = null;
function show(text, busyNow) {
  const line = $("liveStatus");
  line.classList.toggle("busy", busyNow);
  if (!busyNow) { clearInterval(ticker); ticker = null; doing = ""; line.textContent = text; return; }
  if (text !== doing) { doing = text; since = Date.now(); }
  const paint = () => {
    const s = Math.round((Date.now() - since) / 1000);
    line.textContent = doing + (s >= 2 ? ` · ${s}s` : "");
  };
  paint();
  ticker ||= setInterval(paint, 1000);
}

/** A click that says something for him. */
function say(text) {
  if (busy || !ready) return;
  $("input").value = text;
  send();
}

async function send() {
  const text = $("input").value.trim();
  if (!text || !ready) return;
  if (!active()) newChat();
  const c = active();
  c.messages.push({ role: "user", content: text, time: Date.now() });
  if (c.title === "New chat") c.title = text.slice(0, 40);
  saveChats();
  let reply;
  const begin = () => {               // a fresh reply at the end of the chat
    reply = { role: "assistant", content: "", parts: [], time: Date.now() };
    c.messages.push(reply);
    open = { chat: c.id, reply, view: message(reply, extra) };
    if (active() === c) $("messages").append(open.view.el);
  };
  $("input").value = "";
  fitInput();
  renderList();
  busy = true;
  abort = new AbortController();
  const history = toHistory(c.messages);
  begin();
  renderMessages();
  paintControls();
  steer = async () => {
    const text = $("input").value.trim();
    let sent = false;
    try { sent = (await api("/api/chat/note", { chat: c.id, text })).ok; } catch { /* handled below */ }
    if (!sent) { $("chatHint").textContent = "Could not send that now (it needs a tool switched on). It is still in the box."; return; }
    // what it wrote so far stays above; your message comes under it, and it goes on below that
    if (reply.parts.length || reply.ask) {
      reply.done = Date.now();
      reply.ended = "went on below";
      open.view.update();
    } else {
      c.messages.splice(c.messages.indexOf(reply), 1);
      open.view.el.remove();
    }
    const note = { role: "user", content: text, time: Date.now() };
    c.messages.push(note);
    if (active() === c) $("messages").append(message(note, extra).el);
    const ask = reply.ask;
    delete reply.ask;
    open.view.update();
    begin();
    if (ask) { reply.ask = ask; open.view.update(); }
    $("input").value = "";
    fitInput();
    if (active() === c) stick.jump();
    paintControls(currentServerState);
    saveChats();
  };
  let ended = "Done";
  show("Sent to the app", true);
  try {
    for await (const ev of sse("/api/chat", { messages: history, chat: c.id }, abort.signal)) {
      if (ev.type === "ping") continue;
      if (ev.type === "status") { show(ev.text, true); continue; }
      if (ev.type === "usage") { showUsage(ev); if (ev.tps) reply.tps = ev.tps; continue; }
      if (ev.type === "approve") reply.ask = ev;
      else if (ev.type === "changed") reply.changed = ev;
      else if (ev.type === "finish" && ev.reason === "length") reply.error = "Stopped: the context is full. Type continue.";
      else if (ev.type === "error") reply.error = ev.message;
      else take(reply, ev);
      if (ev.type === "approve") show("Waiting for you: press Allow or Deny", true);
      else if (ev.type === "reasoning") show("Thinking", true);
      else if (ev.type === "content") show("Writing the reply", true);
      else if (ev.type === "tool") show(`Finished ${ev.name}`, true);
      else if (ev.type === "cut" && ev.state === "start") show("Clearing the chat, the place in the work is kept", true);
      else if (ev.type === "cut") show("Going on with the work", true);
      open.view.update();
      if (active() === c) stick.added();
    }
  } catch (e) {
    if (e.name !== "AbortError") reply.error = e.message;
    else ended = "Stopped by you";
  } finally {
    busy = false;
    project.show(chatId(), true);
    abort = null;
    steer = null;
    delete reply.ask;
    if (reply.error) ended = "Stopped with an error";
    reply.ended = ended;
    show(ended, false);
    reply.done = Date.now();
    if (!reply.parts.length && !reply.error) reply.content = "(no reply)", reply.parts.push({ kind: "text", text: reply.content });
    for (const p of reply.parts) if (p.kind === "cut" && !p.done) Object.assign(p, { done: true });
    open.view.update();
    open = null;
    showPlan();
    if (active() === c) stick.added();
    saveChats();
    paintControls();
  }
}

