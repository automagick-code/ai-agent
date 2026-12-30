// "Activity": what the agent did on this PC, written down by the app itself (core/activity.py). The page (Jobs, Activity), the box beside the chat while it works, and the red marks in a reply.
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";
import { pills, info } from "./opts.js";
import { row_ as line_, rows as lines_ } from "./act_line.js";
import * as diary from "./diary.js";
import * as gone from "./gone.js";

const LEVELS = [[2, "Look at this"], [1, "Worth knowing"], [0, "Everything"]];
const TAGS = [["", "All kinds"], ["new", "Not seen yet"], ["away", "While I was away"], ["gone", "Deleted"], ["made", "New files"], ["changed", "Changed files"], ["internet", "Internet"], ["sent", "Sent out"], ["programs", "Programs"], ["commands", "Commands"], ["installed", "Installed"], ["system", "System and settings"], ["refused", "Not allowed"]];
const DAYS = [["1", "Today"], ["2", "2 days"], ["7", "7 days"], ["30", "30 days"], ["400", "All"]];
const WHO = { you: "you, in a chat", timer: "a timed job", outside: "a trusted connection" };
const at = { level: 1, tag: "", days: "1", find: "" }, open = new Set();
let mode = "diary", top_ = null, page = null, d = null, left = null, said = "", hands = null, busy = 0, count = { fresh: 0, chat: 0 }, away = 5, touched = Date.now(), side = null;
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = (s) => new Date(s * 1000).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const query = (more) => "/api/activity?" + new URLSearchParams(Object.entries(more).filter(([, v]) => v !== "" && v !== 0));

/** One word to the log; then what is on the screen is read again. */
export async function send(body, after) {
  let text = "";
  try { text = (await api("/api/activity", body)).said; } catch (e) { text = e.message; }
  said = text;
  await Promise.all([page?.isConnected ? get() : null, diary.again(), beat()]);
  after?.(text);
  return text;
}

// ---------- the page ----------
const DIARY = { send, title: (chat) => hands?.title(chat), goTo: (chat) => hands.open(chat), fresh: () => count.fresh, seenAll: () => send({ seen_all: true }), changed: () => Promise.all([diary.again(), beat()]) };
/** The name of a chat, as something to click; "" = there is none to open. */
export const chatLink = (chat) => (hands?.title(chat) ? h("button", { type: "button", class: "link small", onclick: () => hands.open(chat) }, `Open the chat \u201c${hands.title(chat)}\u201d`) : "");
/** First the diary; the single steps, his rules and the files left behind are one click behind it. */
export function activityTab() {
  if (!top_) top_ = h("div", {});
  if (!page) page = h("div", {});
  if (mode === "steps") get();
  top_.replaceChildren(h("div", { class: "row act-mode" }, pills([["diary", "Diary"], ["steps", "All steps"]], mode, (v) => { mode = v; activityTab(); })), mode === "diary" ? diary.diaryPage(DIARY) : page);
  return [top_];
}
export const forgetActivity = () => { diary.forget(); top_ = null; page = null; d = null; left = null; said = ""; };

async function get() {
  const mine = ++busy;
  try { const got = await api(query({ ...at })); if (mine === busy) { d = got; draw(); } } catch (e) { said = e.message; draw(); }
  if (left) try { left = (await api("/api/activity?left=1")).left; draw(); } catch { /* the list stays as it was */ }
}

function draw() {
  if (!page) return;
  if (!d) return page.replaceChildren(h("p", { class: said ? "warn" : "muted small" }, said || "Loading\u2026"));
  const pick = (key, list) => h("select", { "aria-label": key === "tag" ? "Kind" : "Time", onchange: (e) => { at[key] = e.target.value; get(); } }, list.map(([v, t]) => h("option", { value: v, selected: at[key] === v }, t)));
  const find = page.querySelector(".act-find") || h("input", { type: "search", class: "act-find", placeholder: "Search: a file, a program, a job", "aria-label": "Search the log", oninput: (e) => { at.find = e.target.value; clearTimeout(draw.wait); draw.wait = setTimeout(get, 300); } });
  const typing = document.activeElement === find;
  page.replaceChildren(h("div", { class: "row act-top" }, pills(LEVELS.map(([v, t]) => [String(v), `${t}${v ? ` (${v === 2 ? d.counts[2] : d.counts[1] + d.counts[2]})` : ""}`]), String(at.level), (v) => { at.level = Number(v); get(); }), pick("days", DAYS), pick("tag", TAGS), find,
    count.fresh ? button("All seen", () => send({ seen_all: true })) : ""),
  h("p", { class: "note" + (said ? "" : " hidden"), role: "status" }, said),
  ...(d.jobs.length ? d.jobs.map(job) : [h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, at.level === 2 ? "Nothing that needs a look." : "Nothing here."))]),
  d.cut ? h("p", { class: "muted small" }, "There is more. Choose fewer days or a kind.") : "",
  leftovers(), rules());
  if (typing) find.focus();
}

function job(j) {
  const away_ = j.rows.some((r) => !r.here), key = `job-${j.run}`;
  return h("details", { class: "perm-card act-job", open: open.has(key) || j.level === 2 && j.new > 0 && !open.has(`shut-${j.run}`), ontoggle: (e) => { (e.target.open ? open.add(key) : open.delete(key)); if (!e.target.open) open.add(`shut-${j.run}`); } },
    h("summary", {}, h("i", { class: `act-dot l${j.level}` }), h("b", {}, j.title), h("span", { class: "muted small" }, ` ${day(j.began)}, ${clock(j.began)} \u00b7 started by ${WHO[j.who] || j.who}${away_ && j.who === "you" ? ", you were away" : ""} \u00b7 ${j.rows.length} step${j.rows.length > 1 ? "s" : ""}`)),
    h("div", { class: "act-rows" }, lines_(j.rows, { title: j.title, open, send })),
    h("div", { class: "row pad-y" }, j.rows.some((r) => !r.seen) ? button("All of this is OK", () => send({ seen_run: j.run }), "primary") : "", hands?.title(j.chat) ? button("Open the chat", () => hands.open(j.chat)) : ""));
}

/** What it made and left lying about. */
function leftovers() {
  const look = async () => { left = (await api("/api/activity?left=1")).left; draw(); }, picked = () => [...page.querySelectorAll(".act-left input:checked")].map((x) => x.value);
  const one = (x) => h("div", { class: "perm-row act-left" }, h("label", { class: "perm-text voice-model" }, h("input", { type: "checkbox", value: x.path }), h("span", {}, x.path, h("div", { class: "muted small" }, `${day(x.at)} \u00b7 ${x.title}`))),
    h("span", { class: "answer-wrap" }, x.outside ? h("span", { class: "act-why" }, "outside its folders") : "", button("Open the folder", () => send({ folder: x.path }))));
  return h("details", { class: "perm-card", open: open.has("left"), ontoggle: (e) => { if (e.target.open) { open.add("left"); if (!left) look(); } else open.delete("left"); } }, h("summary", {}, `Files it left on this PC${left ? ` (${left.length})` : ""}`, info("Every file it made that is still there, the ones outside its own folders first. What you delete here goes into the app's trash.")),
    !left ? h("p", { class: "muted small" }, "Loading\u2026") : left.length ? [...left.slice(0, 200).map(one), left.length > 200 ? h("p", { class: "muted small" }, `And ${left.length - 200} more.`) : "", h("div", { class: "row pad-y" }, button("Delete the ticked ones", async () => { const paths = picked(); if (paths.length && await ask(`Move ${paths.length} file${paths.length > 1 ? "s" : ""} to the trash?`)) send({ remove: paths }); }))] : h("p", { class: "muted small" }, "None."));
}

const rules = () => (d.rules.length ? h("details", { class: "perm-card", open: open.has("rules"), ontoggle: (e) => { if (e.target.open) open.add("rules"); else open.delete("rules"); } }, h("summary", {}, `Your rules (${d.rules.length})`),
  d.rules.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, r.says), h("span", { class: "answer-wrap" }, h("span", { class: r.always ? "act-why" : "muted small" }, r.always ? "always shown" : "is fine"), button("Remove", () => send({ drop: r.id })))))) : "");

// ---------- beside the chat ----------
/** hands: chat() = the open chat, title(chat), open(chat), page() = shows the page Activity. */
export function start(given) {
  hands = given; side = $("actPanel");
  for (const what of ["pointerdown", "keydown", "wheel", "pointermove"]) addEventListener(what, () => { touched = Date.now(); }, { passive: true, capture: true });
  $("lookBtn").onclick = () => { mode = "diary"; diary.lookAt(); hands.page(); };
  addEventListener("agent-step", () => setTimeout(rowsBeside, 400));       // chat.js: a step of a reply is done
  addEventListener("agent-open", (e) => show(e.detail));                   // reply.js: a red mark was clicked
  beat(); setInterval(beat, 15000);
}

/** Tells the app that he sits here (the window is in front, and he has moved something lately), and asks what is new. */
async function beat() {
  const here = !document.hidden && document.hasFocus() && Date.now() - touched < away * 60000;
  try { count = await api("/api/activity/here", { here, chat: hands.chat() || "" }); } catch { return; }
  away = count.away || 5;
  gone.news(count.gone || []);
  $("lookBtn").classList.toggle("hidden", !count.fresh);
  $("lookBtn").textContent = `Look at this (${count.fresh})`;
  await rowsBeside();
}

export async function rowsBeside() {
  if (side && !document.hidden) await diary.beside(side, hands?.chat(), { all: () => { mode = "diary"; hands.page(); }, changed: DIARY.changed, send });
}

/** One line in a window of its own: from the red mark in a reply. */
async function show(id) {
  const box = h("div", { class: "page" }), dialog = h("dialog", { class: "dialog storage-window", "aria-label": "What it did" }, h("div", { class: "row window-head" }, h("h1", {}, "What it did"), button("Close", () => dialog.close())), box);
  const fill = async (text = "") => { try { const { row } = await api(`/api/activity?id=${id}`); open.add(`act-${row.id}`); box.replaceChildren(h("p", { class: "note" + (text ? "" : " hidden") }, text), h("div", { class: "perm-card" }, line_(row, { title: row.title, open, send: (body) => send(body, fill) }))); } catch (e) { box.replaceChildren(h("p", { class: "warn" }, e.message)); } };
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog); dialog.showModal(); fill();
}
