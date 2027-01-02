// Chat page. Conversations live in the server, with localStorage as a fallback.
import { api, sse, h, $ } from "./api.js";
import { initPicker, pickerState } from "./model_picker.js";
import * as names from "./chat_names.js";
import { toHistory } from "./history.js";
import { message, take } from "./reply.js";
import { steady } from "./live_open.js";
import { askBox } from "./askbox.js";
import { follow } from "./follow.js";
import * as fileLinks from "./file_links.js";
import * as meter from "./ctxmeter.js";
import * as plan from "./plan_panel.js";
import * as project from "./project_pick.js";
import * as roadmap from "./roadmap.js";
import * as voice from "./voice.js";
import * as dictated from "./dictated.js";
import * as pictures from "./pictures.js";
import { answered, on as talks } from "./talk.js";
import { leaves } from "./chat_delete.js";
import * as waiting from "./waiting.js";
import * as working from "./working.js";
import * as jobLive from "./job_live.js";
import * as jobRun from "./job_run.js";
import * as results from "./results.js";
import * as hidden from "./hidden_chats.js";
import * as activity from "./activity.js";
import { chatSearch } from "./chat_search.js";

const KEY = "local-agent-chats-v1";
let chats = [];
let activeId = null;
const runs = new Map();       // chat id -> its reply that is being written: { reply, view, steer, abort, doing, since }. The model takes one after the other (core/turns.py)
const run = () => runs.get(activeId);
const atWork = () => run() || jobLive.going(activeId);      // an answer, or a timed job of this chat
const filled = () => Boolean($("input").value.trim() || pictures.waits() || pictures.waiting().length);      // is there something to send?
let ready = false;
let nav = null;
let stick = null;            // keeps the chat at its end (follow.js)
let usage = null; // {used, ctx} from the last reply
let currentServerState = { server: { key: "", state: "idle" } };

function loadChats() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}

async function saveChats() {
  // the list stays short (30 chats, 6 MB); what leaves it is kept by the app and found with the search (core/old_chats.py)
  const size = (c) => JSON.stringify(c).length, gone = [];
  let all = chats.reduce((n, c) => n + size(c), 0);
  for (let i = chats.length - 1; i > 0 && (i >= 30 || all > 6_000_000); i--) if (chats[i].id !== activeId && !runs.has(chats[i].id) && !chats[i].job) { gone.push(chats[i]); all -= size(chats[i]); }
  if (gone.length) try { await api("/api/chats/old", { keep: gone }); chats = chats.filter((c) => !gone.includes(c)); renderList(); hidden.look(); } catch { /* they stay in the list */ }
  try { localStorage.setItem(KEY, JSON.stringify(chats)); } catch { /* */ }
  try { await api("/api/chats", { chats: chats }); } catch { /* server save optional */ }
}
const active = () => chats.find((c) => c.id === activeId);

export async function init(showView) {
  nav = showView;
  stick = follow($("messages"));
  fileLinks.start(() => activeId || "");
  plan.speaks(say);
  voice.init({
    box: () => $("input").value, answer: () => active()?.messages.findLast((m) => m.role !== "user" && m.done && m.content)?.content || "", busy: () => Boolean(run()), far: () => plan.far() || run()?.doing || "",
    set: (text) => { $("input").value = text; $("input").dispatchEvent(new Event("input")); $("input").focus(); },
    send: () => { if (ready) $("composer").requestSubmit(); }, tell: (text) => { $("talkHint").textContent = text; },
    allow: (yes) => { const b = [...document.querySelectorAll("#messages .ask-card")].at(-1)?.querySelectorAll("button")[yes ? 0 : 1]; b?.click(); return Boolean(b); },
  });
  try { $("codeBtn").classList.toggle("hidden", localStorage.getItem("codeButton") !== "yes"); } catch { /* it stays away */ }
  $("input").addEventListener("keydown", (e) => { if (e.ctrlKey && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "e") { e.preventDefault(); $("codeBtn").click(); } });
  $("codeBtn").onclick = () => {
    const box = $("input"), a = box.selectionStart, b = box.selectionEnd, t = box.value, nl = a && t[a - 1] !== "\n" ? "\n" : "";
    box.value = `${t.slice(0, a)}${nl}\`\`\`\n${t.slice(a, b)}\n\`\`\`${t.slice(b)}`;
    box.dispatchEvent(new Event("input"));
    box.focus();
    box.selectionStart = box.selectionEnd = a + nl.length + 4 + (b - a);
  };
  project.init(chatId, () => { renderMessages(!stick.on); }, say);
  roadmap.init({ open: goTo, begin: beginIn });
  chatSearch(openChat);
  hidden.start(async (id) => { await openChat({ chat: id, old: true }); hidden.look(); });
  $("messages").tabIndex = 0;          // so the arrow keys work in it
  // while the model works: text in the box is sent to it; an empty box makes the button Stop
  $("composer").onsubmit = async (e) => { e.preventDefault(); const wait = dictated.before(); if (wait && !(await wait)) return; if (pictures.waits()) await pictures.done(); const r = run(), job = !r && jobLive.going(activeId); if (job) { if (filled()) toJob(job); else jobLive.stop(job); } else if (!r) send(); else if (filled()) r.steer(); else r.abort.abort(); };
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!atWork() || filled()) $("composer").requestSubmit(); }
  });
  pictures.init({ now: active, chat: () => { if (!active()) newChat(); return active(); }, changed: () => { saveChats(); paintControls(currentServerState); } });
  inputShown.observe($("input"));
  $("input").addEventListener("input", () => {
    if (atWork()) paintControls(currentServerState);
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
  working.start({ has: (id) => Boolean(id) && chats.some((c) => c.id === id), paint: renderList, came: (r) => { if (!chats.some((c) => c.id === r.home)) jobChat(r.job, r.name); }, looked: () => { jobLive.live($("messages"), activeId); jobRun.runBar($("runBar"), activeId); paintControls(currentServerState); if (!run()) showDoing(); } });
  jobLive.start({ grew: () => stick.added(), ended: () => setTimeout(news, 400), has: (id) => Boolean(active()?.messages.some((m) => m.run?.run === id)), reads: () => !stick.on });
  jobRun.start(() => { moveRuns(); renderList(); if (active()?.messages.some((m) => m.run)) renderMessages(!stick.on); });
  addEventListener("job-chat", async (e) => {
    const at = jobRun.homeOf(e.detail.job);
    if (at && !at.startsWith("job-") && await bring(at)) return goTo(at);
    await jobChat(e.detail.job, e.detail.name);
    goTo(`job-${e.detail.job}`);
  });
  waiting.start({ title: (id) => chats.find((c) => c.id === id)?.title || "", open: goTo, goOn, answered: asked, rules: () => showView("tools", "rules"),
    say: (id, text) => { goTo(id); if (!ready || runs.has(id)) { $("input").value = text; fitInput(); $("input").focus(); } else send(chats.find((c) => c.id === id), text); } });
  results.start({ title: (id) => chats.find((c) => c.id === id)?.title || "", open: goTo, page: () => showView("tools", "results"), job: (job, name) => dispatchEvent(new CustomEvent("job-chat", { detail: { job, name } })) });
  activity.start({ chat: () => activeId, title: (id) => chats.find((c) => c.id === id)?.title || "", open: goTo, page: () => showView("tools", "activity") });
  renderList();
  renderMessages();
  paintControls();
}

/** After chats were deleted on the page Storage. */
export async function reload() {
  chats = (await api("/api/chats")).chats || [];
  if (!chats.some((c) => c.id === activeId)) activeId = chats[0]?.id || null;
  renderList();
  renderMessages();
}

export function onShow() { $("input").focus(); pictures.look(); }
/** The line under "How can I help?". The model loads by itself, so mostly there is nothing for him to do (his word, 12-27). */
const loads = () => currentServerState?.server?.state === "starting";
const standing = () => (ready ? "Type a message below." : loads() || !currentServerState ? "Your model is loading. You can type already." : currentServerState.server.state === "error" ? "The model did not load. Choose one below, beside the microphone." : "No model is loaded. Choose one below, beside the microphone.");
export function onState(s) {
  ready = s.server.state === "ready";
  currentServerState = s;
  const line = document.querySelector("#messages .empty-line");
  if (line) line.textContent = standing();
  paintControls(s);
  pictures.model(`${s.server.key} ${s.server.state}`);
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

/** The chat of a timed job (job_run.js). Made when its first run begins, or when he opens it; what it found before comes along. */
async function jobChat(job, name) {
  const id = `job-${job}`;
  let c = chats.find((x) => x.id === id);
  if (c) return c;
  c = { id, job: Number(job), title: name, name: "his", messages: [] };
  chats.unshift(c);
  activeId ||= id;
  renderList();
  try {
    const { rows } = await api(`/api/results?job=${job}`);
    const there = new Set(c.messages.map((m) => m.run?.id));
    c.messages.unshift(...rows.slice(0, 20).reverse().filter((r) => !there.has(r.id)).map(ranAs));
  } catch { /* only from now on */ }
  saveChats();
  renderList();
  if (activeId === id) renderMessages();
  return c;
}
/** A chat that may be hidden: it comes back into the list. */
async function bring(id) {
  let c = chats.find((x) => x.id === id);
  if (c) return c;
  try { c = (await api("/api/chats/old", { back: id })).chat; } catch { return null; }
  if (!c) return null;
  chats.unshift(c);
  hidden.look();
  return c;
}

/** His word 01-01 07:30: the runs belong into the chat that made the job. What stood in a chat of the job's own goes there, in its place by time. */
function moveRuns() {
  let moved = false;
  for (const from of chats.filter((c) => c.job)) {
    const to = chats.find((c) => c.id === jobRun.homeOf(from.job));
    if (!to || to === from || runs.has(to.id) || runs.has(from.id)) continue;
    for (const m of from.messages.filter((x) => x.run && !to.messages.some((y) => y.run?.id === x.run.id))) {
      const at = to.messages.findIndex((x) => x.role === "user" && x.time > m.time);      // before what he wrote later, never between a question and its answer
      to.messages.splice(at < 0 ? to.messages.length : at, 0, m);
    }
    from.messages = from.messages.filter((x) => !x.run);
    if (!from.messages.length) { chats = chats.filter((c) => c !== from); if (activeId === from.id) { activeId = to.id; renderMessages(); } }
    moved = true;
  }
  if (moved) saveChats();
}
const ranAs = (r) => ({ role: "assistant", content: [r.short, r.text].filter(Boolean).join("\n\n"), time: r.at * 1000, done: r.at * 1000, run: r });

/** What timers brought (core/timers.py): it goes into the chat it came from, or into one called "Timers". */
let had = [];
export async function news() {
  let got = [];
  try { got = (await api("/api/timers/news", { had, chats: chats.map((c) => c.id) })).news || []; had = []; } catch { return; }
  if (!got.length) return;
  const goes = [];
  for (const n of got) {
    let c = chats.find((x) => x.id === n.chat);
    if (!c && n.run && !n.chat.startsWith("job-")) c = await bring(n.chat);
    if (!c && (n.run || n.chat.startsWith("job-"))) c = await jobChat(n.job, n.named);
    if (!c && n.title) { c = { id: n.chat, title: n.title, messages: [] }; chats.unshift(c); activeId ||= c.id; }      // he wrote from his phone (core/reach)
    c ||= chats.find((x) => x.id === "timers");
    if (!c) { c = { id: "timers", title: "Timers", messages: [] }; chats.unshift(c); activeId ||= c.id; }
    if (runs.has(c.id)) continue;       // not in the middle of a reply: it comes with the next look
    if (n.run && c.messages.some((m) => m.run?.id === n.run.id)) { had.push(n.id); continue; }
    if (!c.messages.some((m) => m.news === n.id)) {
      if (n.said) c.messages.push({ role: "user", content: n.said, time: n.at * 1000 });
      c.messages.push({ role: "assistant", content: n.text, parts: [{ kind: "text", text: n.text }], time: n.at * 1000, done: n.at * 1000, news: n.id, ...(n.run ? { run: n.run } : {}) });
      if (n.run) c.messages = c.messages.filter((m, k, all) => !m.run || all.slice(k).filter((x) => x.run).length <= 60);      // older ones stay on the page Results
      if (n.go && n.chat === c.id) goes.push([c, n.go]);
    }
    had.push(n.id);
  }
  if (got.some((n) => n.run)) dispatchEvent(new Event("job-results"));
  await saveChats();
  renderList();
  renderMessages(!stick.on);
  for (const [c, text] of goes) send(c, text);      // what a step waited for is there (core/waits.py)
}

/** From another page: a new chat with the beginning of a message; he writes on. */
export function fill(text) { nav?.("chat"); newChat(); $("input").value = text; fitInput(); $("input").focus(); }

/** From another page: a new chat with this message. false = it is only typed in (no model is ready). */
export function start(text) {
  nav?.("chat");
  newChat();
  $("input").value = text;
  fitInput();
  if (!ready) return false;
  send();
  return true;
}

function paintControls(s) {
  const busy = Boolean(atWork());
  if (busy && !filled()) {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M5 5h14v14H5z"/></svg>';
  } else {
    $("sendBtn").innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>';
  }
  $("sendBtn").disabled = !busy && !ready;
  $("chatHint").textContent = ready || busy || loads() ? "" : "Choose a model and press play to start chatting.";
  // port chip: show when server has a port (connected), hide when idle
  const chip = $("portChip");
  if (s && s.server && s.server.port) { chip.classList.remove("hidden"); $("portNum").textContent = s.server.port; }
  else { chip.classList.add("hidden"); }
  // context ring (right panel)
  if (s?.server && !usage) meter.set(null, s.server.ctx);
  // model pill: name, and a dot that is green when the model is ready
  if (s && s.server) {
    const st = s.server.state;
    $("modelName").textContent = (s.server.label || "Model").split(" · ")[0].split(":")[0] + " ▴";
    $("modelDot").className = "dot " + (st === "ready" ? "ready" : st === "starting" ? "starting" : "down");
    $("modelPill").title = (s.server.label ? s.server.label + ". " : "") + (st === "ready" ? "Model loaded and ready" : st === "starting" ? "Model is loading…" : "No model loaded");
  }
}

function showUsage(ev) {
  usage = ev;
  meter.set(ev.used, ev.ctx);
}

// The message box grows as you type (up to 200px) and the chat moves up with it,
// so a word that wraps to a new line never ends up hidden.
let inputWide = 0;
const inputShown = new ResizeObserver(([e]) => { const wide = Math.round(e.contentRect.width); if (wide !== inputWide) { inputWide = wide; if (wide) fitInput(); } });      // shown again, or another width: measured anew
function fitInput() {
  const input = $("input");
  input.style.height = "auto";
  if (!input.scrollHeight) return;                    // another page covers the chat: nothing to measure, 0 would shut the box (his word 12-29 22:34)
  input.style.height = Math.min(input.scrollHeight, 200) + "px";
  if (input.selectionEnd === input.value.length) input.scrollTop = input.scrollHeight;
  stick.added();
}

/** A question was answered elsewhere: its card goes. */
function asked(id) { for (const r of runs.values()) if (r.reply?.ask?.id === id) { delete r.reply.ask; r.view.update(); } }
/** From the list of what waits: this chat goes on, also while he looks at another one. */
function goOn(id) {
  const c = chats.find((x) => x.id === id);
  if (!c) throw new Error("This chat is not in the list any more.");
  if (!ready) throw new Error("No model is loaded. Choose one in the chat first.");
  if (runs.has(id)) throw new Error("This chat works already.");
  send(c, "go on");
}

/** From the search and from other pages: {chat, old}; an old one is fetched back into the list first. */
export async function openChat(hit) {
  if (hit.old && !chats.some((c) => c.id === hit.chat)) { chats.unshift((await api("/api/chats/old", { back: hit.chat })).chat); await saveChats(); await api("/api/chats/old", { forget: hit.chat }); }
  return goTo(hit.chat);
}

/** Shows a chat. false = it is not there any more. */
function goTo(id, at = 0) {
  if (!chats.some((c) => c.id === id)) return false;
  activeId = id;
  renderList(); renderMessages(); paintControls(currentServerState); showDoing();
  nav?.("chat");
  if (at) {                                           // the place in the chat where it happened, else nothing seems to happen when this chat is open already
    const n = active().messages.findLastIndex((m) => (m.time || 0) / 1000 <= at + 5), el = $("messages").children[n];
    if (el) setTimeout(() => { el.scrollIntoView({ block: "start" }); el.classList.add("here"); setTimeout(() => el.classList.remove("here"), 2500); }, 80);
  }
  return true;
}

/** A chat of this project with his first message (roadmap.js): this one when it is empty, else a new one. */
async function beginIn(projectId, text) {
  if (!ready) throw new Error("Choose a model and press play first.");
  newChat();
  await api("/api/projects", { chat: activeId, project: projectId });
  project.show(chatId(), true);
  send(active(), text);
}

const kept = () => { saveChats(); renderList(); };
const named = (c) => names.rename(c, kept, runs.has(c.id));
/** The chat of a job stands in the list while it runs and until he has ticked its results off; one he wrote into, or looks at, stays. */
const inList = (c) => !c.job || c.id === activeId || Boolean(working.state(c.id)) || jobRun.open(c.job) || c.messages.some((m) => m.role === "user");
function renderList() {
  const item = (c) => h("div", { class: "chat-item" + (c.id === activeId ? " active" : "") + (runs.has(c.id) || working.state(c.id) ? " works" : "") + ((working.state(c.id) || (runs.has(c.id) ? "works" : "")) === "works" ? " shine-in" : "") },
    h("button", { class: "title", title: [c.title, runs.get(c.id)?.doing, "Double click: name it yourself"].filter(Boolean).join("\n"), onclick: (e) => { if (e.detail === 2) named(c); else if (e.detail < 2) goTo(c.id); }, onkeydown: (e) => { if (e.key === "F2") named(c); } }, c.title), (c.job ? jobRun.open(c.job) : jobRun.openIn(c.id)) ? h("span", { class: "job-new", title: "Results you have not ticked off" }, String(c.job ? jobRun.open(c.job) : jobRun.openIn(c.id))) : "",
    runs.has(c.id) || c.job ? "" : h("button", { class: "del hide", title: "Hide this chat. It goes into the list \"Hidden chats\" below, nothing is lost", "aria-label": `Hide ${c.title}`, onclick: () => hideChat(c.id) }, "\u2013"),
    h("button", { class: "del", title: "Delete chat", onclick: () => deleteChat(c.id) }, "✕"));
  const jobs = chats.filter((c) => c.job && inList(c));
  $("jobChats").replaceChildren(...(jobs.length ? [h("div", { class: "side-label" }, "Timed jobs"), ...jobs.map(item)] : []));
  $("chatList").replaceChildren(...chats.filter((c) => !c.job).map(item));
}

/** Out of the list, kept as it is (core/old_chats.py); "Hidden chats" below the list brings it back. */
async function hideChat(id) {
  const c = chats.find((x) => x.id === id);
  if (!c || runs.has(id)) return;
  if (c.messages.length) try { await api("/api/chats/old", { keep: [c] }); } catch (e) { $("chatHint").textContent = `It could not be hidden: ${e.message}`; return; }
  chats = chats.filter((x) => x.id !== id);
  if (activeId === id) activeId = chats.find((x) => inList(x))?.id || null;
  await saveChats();
  renderList();
  renderMessages();
  hidden.look();
}

async function deleteChat(id) {
  if (!await leaves(id, chats.find((c) => c.id === id)?.title || "", () => runs.get(id)?.abort.abort())) return;
  runs.get(id)?.abort.abort();
  pictures.forget(id);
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
  line.append(`${m.undone ? "Undone" : "Files"}${m.undone || !m.done ? `: ${names.slice(0, 4).join(", ")}${n > 4 ? "…" : ""}` : ""} `,
    m.done ? h("button", { type: "button", class: "link", onclick: flip }, m.undone ? "Put back" : "Undo") : "");
  if (m.undoNote) line.append(h("div", { class: "warn" }, m.undoNote));
  return m.done && !m.undone ? h("div", {}, line, fileLinks.files(m.changed.files, fileLinks.answerInFile(m))) : line;
}

function askCard(m) {
  const card = askBox(m.ask, async (ok, note, change, keep, later) => {
    const id = m.ask.id, r = run();
    delete m.ask;
    card.remove();
    if (note && r?.said) r.said(note);
    try { await api("/api/agent/approve", { id, ok, note, change, keep, later }); } catch (e) { m.error = e.message; }
  });
  return card;
}

/** A Windows message, only when he looks at something else. */
const notice = (title, text) => { if (document.hidden || !document.hasFocus()) api("/api/notice", { title: `${document.title}: ${title}`, text: text || "" }).catch(() => {}); };

const extra = { ask: askCard, changed: changedLine, say };

const showPlan = () => plan.show(chatId(), Boolean(run()));   // the panel beside the chat

function renderMessages(stay = false) {
  jobRun.runBar($("runBar"), activeId);
  pictures.draw();                                    // what waits in the box belongs to the chat that is shown
  showPlan();
  project.show(chatId());
  const box = $("messages");
  const c = active();
  if (!c || !c.messages.length) {
    box.replaceChildren(c?.job ? h("div", { class: "muted small" }, "No result yet. Each run of this job leaves one here. A run starts with an empty memory, so what stands here does not fill it.") : h("div", { class: "empty-chat" }, h("div", { class: "big" }, "How can I help?"),
      h("div", { class: "empty-line" }, standing()), project.jobs()));
    jobLive.live(box, activeId);
    return;
  }
  // the reply that is being written keeps its element, also when you look at another chat in between
  const at = box.scrollTop;
  const put = () => { box.replaceChildren(...c.messages.map((m) => (m === run()?.reply ? run().view.el : m.run ? jobRun.card(m) : message(m, extra).el))); jobLive.live(box, activeId); if (stay) box.scrollTop = at; };
  if (!stay) { put(); stick.jump(); } else steady(put);
}

// What is happening right now, under the chat. Counts up so a silent wait is visible.
let ticker = null, ended = "";
function showDoing() {
  const r = run(), line = $("liveStatus");
  line.classList.toggle("busy", Boolean(r));
  if (!r) { const job = jobLive.going(activeId); clearInterval(ticker); ticker = null; line.classList.toggle("busy", Boolean(job)); line.textContent = job ? jobLive.doing(job) : ended; if (!job) ended = ""; return; }
  const s = Math.round((Date.now() - r.since) / 1000);
  line.textContent = r.doing + (s >= 2 ? ` · ${s}s` : "");
  ticker ||= setInterval(showDoing, 1000);
}
function does(r, text) {
  if (text !== r.doing) { const turn = /turn/.test(text) !== /turn/.test(r.doing || ""); r.doing = text; r.since = Date.now(); if (turn) renderList(); }
  if (run() === r) showDoing();
}

/** A click that says something for him. */
function say(text) {
  if (run() || !ready || !active()) return;
  send(active(), text);
}

/** What stands in the box goes to an answer, or a job, that is at work. null = it did not take it. */
async function note(c, to) {
  const text = $("input").value.trim(), pics = [...pictures.waiting()], more = { ...dictated.with_(text), ...(pics.length ? { pics } : {}) };
  let sent = false;
  try { sent = (await api("/api/chat/note", { chat: to, text: pictures.withMarks(text, pics) + (more.note || "") })).ok; } catch { /* handled below */ }
  if (!sent) { $("chatHint").textContent = "Could not send that now (it needs a tool switched on). It is still in the box."; return null; }
  pictures.take(c, pics);
  dictated.clear();
  $("input").value = "";
  fitInput();
  return { text, more };
}
/** To the timed job that runs in this chat: it reads it at its next step. His words come back as a part of the run. */
async function toJob(job) { if (await note(active(), job.chat)) { stick.jump(); paintControls(currentServerState); } }

/** given: text for that chat instead of what stands in the box. */
async function send(chat = null, given = "") {
  const text = given || $("input").value.trim();
  if (!text && (given || !pictures.waiting().length) || !ready) return;
  if (!chat && !active()) newChat();
  const c = chat || active();
  if (runs.has(c.id)) return;
  const pics = given ? [] : pictures.take();
  c.messages.push({ role: "user", content: text, time: Date.now(), ...(pics.length ? { pics } : {}), ...(given ? {} : dictated.sent(text)) });
  if (c.title === "New chat") c.title = text.slice(0, 40) || "Picture";
  saveChats();
  let reply;
  const r = { abort: new AbortController(), doing: "Sent to the app", since: Date.now() };
  const begin = () => {               // a fresh reply at the end of the chat
    reply = { role: "assistant", content: "", parts: [], time: Date.now() };
    c.messages.push(reply);
    Object.assign(r, { reply, view: message(reply, extra) });
  };
  if (!given) { $("input").value = ""; fitInput(); }
  const history = toHistory(c.messages);
  begin();
  runs.set(c.id, r);
  renderList();
  if (active() === c) { renderMessages(); paintControls(currentServerState); showDoing(); }
  r.said = (text, more = {}) => {                                       // your words stand in the chat, and it goes on below them
    // what it wrote so far stays above; your message comes under it, and it goes on below that
    if (reply.parts.length || reply.ask) {
      reply.done = Date.now();
      reply.ended = "went on below";
      r.view.update();
    } else {
      c.messages.splice(c.messages.indexOf(reply), 1);
      r.view.el.remove();
    }
    const note = { role: "user", content: text, time: Date.now(), ...more };
    c.messages.push(note);
    if (active() === c) $("messages").append(message(note, extra).el);
    const ask = reply.ask;
    delete reply.ask;
    r.view.update();
    begin();
    if (active() === c) $("messages").append(r.view.el);
    if (ask) { reply.ask = ask; r.view.update(); }
    saveChats();
  };
  r.steer = async () => {
    const got = await note(c, c.id);
    if (!got) return;
    r.said(got.text, got.more);
    if (active() === c) stick.jump();
    paintControls(currentServerState);
    saveChats();
  };
  let last = "Done";
  const started = Date.now(), early = setTimeout(() => names.look(c, [], kept, true), 20000);      // a long job gets its name on the way
  try {
    for await (const ev of sse("/api/chat", { messages: history, chat: c.id, spoken: talks() }, r.abort.signal)) {
      if (ev.type === "ping") continue;
      if (ev.type === "status") { does(r, ev.text); continue; }
      if (ev.type === "usage") { if (active() === c) showUsage(ev); if (ev.tps) reply.tps = ev.tps; continue; }
      if (ev.type === "got") notice(`Downloaded: ${ev.files[0].name}`, `${ev.files[0].why ? `Why: ${ev.files[0].why} ` : ""}${ev.files[0].site ? `From: ${ev.files[0].site}` : ""}`);
      if (ev.type === "approve") reply.ask = ev;
      else if (ev.type === "changed") reply.changed = ev;
      else if (ev.type === "way") reply.way = { site: ev.site, key: ev.key, kept: ev.kept };
      else if (ev.type === "finish" && ev.reason === "length") reply.error = "Stopped: the context is full. Type continue.";
      else if (ev.type === "error") reply.error = ev.message;
      else take(reply, ev);
      if (ev.type === "approve") { does(r, "Waiting for you: press Allow or Deny"); notice("It needs your yes", ev.summary); answered(`It needs your yes. ${ev.summary}`, true); }
      else if (ev.type === "reasoning") does(r, "Thinking");
      else if (ev.type === "content") does(r, "Writing the reply");
      else if (ev.type === "tool") { does(r, `Finished ${ev.name}`); dispatchEvent(new Event("agent-step")); }
      else if (ev.type === "cut" && ev.state === "start") does(r, "Clearing the chat, the place in the work is kept");
      else if (ev.type === "cut") does(r, "Going on with the work");
      r.view.update();
      if (active() === c) stick.added();
    }
  } catch (e) {
    if (e.name !== "AbortError") reply.error = e.message;
    else last = "Stopped by you";
  } finally {
    clearTimeout(early);
    runs.delete(c.id);
    delete reply.ask;
    if (reply.error) last = "Stopped with an error";
    reply.ended = last;
    reply.done = Date.now();
    if (run() === r && last !== "Stopped by you") answered(reply.content || last);
    if (reply.done - started > 60000 && last !== "Stopped by you") notice(last, c.title);
    if (!reply.parts.length && !reply.error) reply.content = "(no reply)", reply.parts.push({ kind: "text", text: reply.content });
    for (const p of reply.parts) if (p.kind === "cut" && !p.done) Object.assign(p, { done: true });
    r.view.update();
    if (active() === c) {
      ended = last;
      showDoing();
      showPlan();
      project.show(chatId(), true);
      stick.added();
    }
    saveChats();
    renderList();
    paintControls(currentServerState);
    if (last === "Done") names.look(c, runs.size ? [] : chats, kept);
  }
}
