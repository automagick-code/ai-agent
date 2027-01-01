// "Waiting for you (3)" on top of the chat list: every question from all chats in one window, answered in any order (core/waiting.py). With nothing waiting it is not there.
import { api, h, $ } from "./api.js";
import { askBox } from "./askbox.js";

let list = [], known = new Set(), hands = null, box = null, drawn = "", said = "", busy = new Set(), turn = 0;
const key = (x) => `${x.kind}:${x.id}`;
const when = (s) => new Date(s * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

/** hands: title(chat) or "", open(chat, at), goOn(chat), say(chat, text), rules(), answered(id): the chat page. */
export function start(given) { hands = given; $("waitBtn").onclick = show; look(); setInterval(look, 3000); }
/** Does a question with Allow and Deny stand in this chat now? */
export const asks = (chat) => list.some((x) => x.kind === "ask" && x.chat === chat);

export async function look() {
  if (document.hidden && !box) return;
  const mine = ++turn;
  let got;
  try { got = (await api("/api/waits/mine")).waiting; } catch { return; }      // the app is away: the page says so already
  if (mine !== turn) return;                                                  // a newer look is on its way
  list = got.filter((x) => x.kind !== "plan" || hands.title(x.chat));         // a job in a chat he has put away long ago does not call him
  for (const id of known) if (!list.some((x) => x.kind === "ask" && x.id === id)) { known.delete(id); hands.answered(id); }
  for (const x of list) if (x.kind === "ask") known.add(x.id);
  paint();
}

function paint() {
  $("waitBtn").classList.toggle("hidden", !list.length);
  $("waitBtn").textContent = `Waiting for you (${list.length})`;
  const now = JSON.stringify([list, [...busy], said, list.map((x) => hands.title(x.chat))]);
  if (!box || now === drawn) return;
  drawn = now;
  const at = document.activeElement?.dataset?.w, top = box.scrollTop;
  box.replaceChildren(h("p", { class: "warn" + (said ? "" : " hidden"), role: "alert" }, said), ...(list.length ? list.map(one) : [h("p", { class: "muted" }, "Nothing is waiting for you any more.")]));
  box.scrollTop = top;
  if (at) ([...box.querySelectorAll("[data-w]")].find((b) => b.dataset.w === at) || box.querySelector("[data-w]"))?.focus({ preventScroll: true });
}

function one(x) {
  const title = hands.title(x.chat), off = busy.has(key(x)), but = (label, act, more = "") => h("button", { type: "button", class: `btn small${more}`, disabled: off, "data-w": key(x) + label, onclick: act }, label);
  const head = h("div", { class: "muted small" }, `${title || (x.chat.startsWith("timer-") ? "A timed job" : "A chat that is not in the list")} \u00b7 ${when(x.at)}${x.kind === "ask" ? " \u00b7 the chat stands still until you answer" : x.kind === "held" ? " \u00b7 it went on without this" : ""}`),
    tail = title ? h("button", { type: "button", class: "link", onclick: () => { box.closest("dialog").close(); hands.open(x.chat, x.at); } }, "Show me the chat") : "";
  if (x.kind === "ask") return askBox(x, (ok, note, change, keep, later) => answer(x, ok, note, change, keep, later), { head, tail, off, key: key(x) });
  if (x.kind === "held") return card(x, but, head);
  return h("div", { class: "ask-card" }, head, h("b", {}, x.summary), x.detail ? h("pre", {}, x.detail) : "",
    x.kind === "plan" ? but("Go on", () => answer(x, true), " primary") : [but("Allow", () => answer(x, true), " primary"), but(x.kind === "held" ? "No" : "Deny", () => answer(x, false))],
    tail);
}

/** What it wanted some time ago, in plain words (core/held_words.py). A step with the mouse or in the browser can not be allowed later: the window looks different by now. */
function card(x, but, head) {
  const there = hands.title(x.open), leave = () => box.closest("dialog").close();
  const forget = () => away(x), again = async () => { if (await away(x)) { leave(); hands.say(x.chat, `Yes, you may do this now: ${x.summary.replace(/^It wanted to /, "")}. Look anew first, then go on with what I had asked for.`); } };
  const line = (label, text) => (text ? h("div", { class: "small" }, h("span", { class: "muted" }, label), text) : "");
  return h("div", { class: "ask-card" }, x.job ? h("div", { class: "muted small" }, `${x.job} \u00b7 ${when(x.at)}`) : head, h("b", {}, x.summary + (x.more ? `, and ${x.more} more step${x.more > 1 ? "s" : ""} like it` : "")),
    line("You had asked: ", x.asked && `\u201c${x.asked}\u201d`), line("", x.why), line("", x.now), x.detail ? h("pre", {}, x.detail) : "",
    x.steps.length > 1 || x.steps[0] && !x.summary.includes(x.steps[0]) ? h("details", { class: "small" }, h("summary", {}, "The steps"), h("ol", {}, x.steps.map((s) => h("li", {}, s)))) : "",
    h("div", { class: "row", style: "margin-top:8px" }, ...(x.moment ? [x.switch ? [but("In this project", () => answer(x, true, "", false, "project")), but("Always", () => answer(x, true, "", false, "always"), x.timed ? " primary" : "")] : x.timed ? but("Open Permissions", () => { leave(); hands.rules(); }) : "", x.timed ? "" : there ? but("Let it try again", again, " primary") : "", but("Forget it", forget)] : [but(x.switch ? "Once" : "Allow", () => answer(x, true), " primary"), ...(x.switch ? [but("In this project", () => answer(x, true, "", false, "project")), but("Always", () => answer(x, true, "", false, "always"))] : []), but("No", () => answer(x, false))]),
      there ? h("button", { type: "button", class: "link", onclick: () => { leave(); hands.open(x.open, x.at); } }, "Show me the chat") : ""));
}
async function away(x) {
  busy.add(key(x)); said = ""; paint();
  try { await api("/api/held", { forget: x.ids }); list = list.filter((y) => key(y) !== key(x)); } catch (e) { said = e.message; }
  busy.delete(key(x)); paint();
  return !said;
}

async function answer(x, ok, note = "", change = false, keep = "", later = false) {
  busy.add(key(x)); said = ""; paint();
  try {
    if (x.kind === "ask") { await api("/api/agent/approve", { id: x.id, ok, note, change, keep, later }); hands.answered(x.id); }
    else if (x.kind === "held") { let item; for (const id of x.moment && keep ? x.ids : [x.id]) ({ item } = await api("/api/held", { id, ok, keep })); if (item.state === "failed") said = `Allowed, but it failed: ${item.result}`; }
    else hands.goOn(x.chat);
    list = list.filter((y) => key(y) !== key(x));
  } catch (e) { said = e.message; }
  busy.delete(key(x)); paint();
  setTimeout(look, 1200);
}

function show() {
  if (box) return;
  box = h("div", { class: "page" }); drawn = said = "";
  const dialog = h("dialog", { class: "dialog storage-window beside", onkeydown: (e) => { if (e.key === "Escape" && !e.defaultPrevented) dialog.close(); }, "aria-label": "Waiting for you" }, h("div", { class: "row window-head" }, h("h1", {}, "Waiting for you"), h("button", { type: "button", class: "btn small", onclick: () => dialog.close() }, "Close")), h("div", { class: "scroll" }, box));
  dialog.addEventListener("close", () => { dialog.remove(); box = null; });
  document.body.append(dialog);
  dialog.show();                                      // not modal: that had locked the page behind it, the voice button with its Pin too (12-29)
  paint();
}
