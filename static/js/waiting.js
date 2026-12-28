// "Waiting for you (3)" on top of the chat list: every question from all chats in one window, answered in any order (core/waiting.py). With nothing waiting it is not there.
import { api, h, $ } from "./api.js";
import { askBox } from "./askbox.js";

let list = [], known = new Set(), hands = null, box = null, drawn = "", said = "", busy = new Set(), turn = 0;
const key = (x) => `${x.kind}:${x.id}`;
const when = (s) => new Date(s * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

/** hands: title(chat) or "", open(chat), goOn(chat), answered(id): the chat page. */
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
    tail = title ? h("button", { type: "button", class: "link", onclick: () => { box.closest("dialog").close(); hands.open(x.chat); } }, "Go to it") : "";
  if (x.kind === "ask") return askBox(x, (ok, note, change) => answer(x, ok, note, change), { head, tail, off, key: key(x) });
  return h("div", { class: "ask-card" }, head, h("b", {}, x.summary), x.detail ? h("pre", {}, x.detail) : "",
    x.kind === "plan" ? but("Go on", () => answer(x, true), " primary") : [but("Allow", () => answer(x, true), " primary"), but(x.kind === "held" ? "No" : "Deny", () => answer(x, false))],
    tail);
}

async function answer(x, ok, note = "", change = false) {
  busy.add(key(x)); said = ""; paint();
  try {
    if (x.kind === "ask") { await api("/api/agent/approve", { id: x.id, ok, note, change }); hands.answered(x.id); }
    else if (x.kind === "held") { const { item } = await api("/api/held", { id: x.id, ok }); if (item.state === "failed") said = `Allowed, but it failed: ${item.result}`; }
    else hands.goOn(x.chat);
    list = list.filter((y) => key(y) !== key(x));
  } catch (e) { said = e.message; }
  busy.delete(key(x)); paint();
  setTimeout(look, 1200);
}

function show() {
  if (box) return;
  box = h("div", { class: "page" }); drawn = said = "";
  const dialog = h("dialog", { class: "dialog storage-window", "aria-label": "Waiting for you" }, h("div", { class: "row window-head" }, h("h1", {}, "Waiting for you"), h("button", { type: "button", class: "btn small", onclick: () => dialog.close() }, "Close")), h("div", { class: "scroll" }, box));
  dialog.addEventListener("close", () => { dialog.remove(); box = null; });
  document.body.append(dialog);
  dialog.showModal();
  paint();
}
