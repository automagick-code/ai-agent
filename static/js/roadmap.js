// The roadmap of the project, over the plan: big things for later, a plain list with their states (core/roadmap.py, web/api_roadmap.py). A click opens one: roadmap_card.js.
import { api, h, $ } from "./api.js";
import { addBox } from "./plan_add.js";
import * as card from "./roadmap_card.js";

const KEY = "roadmap-open";
export const SIGN = { idea: "○", working: "●", done: "✓", dropped: "–" };
export const SAYS = { idea: "an idea", working: "being worked on", done: "done", dropped: "dropped" };
const LEFT = ["idea", "working"];
let chat = "", project = null, map = { items: [], on: false }, adding = null, trouble = "", old = false, sent = 0;
let hands = { open: () => false, begin: async () => {} };

/** open(chat id) shows a chat, begin(project, text) starts one with his message. */
export function init(more) { hands = more; }

/** From project_pick.js, with the project of the chat on the screen. */
export function show(id, now, got) {
  if (id !== chat || now !== project) { adding = null; trouble = ""; old = false; card.close(); }
  chat = id; project = now; map = got || { items: [], on: false };
  paint();
}

/** How an item stands, in a few words. */
export function stands(i) {
  if (i.state !== "working") return SAYS[i.state];
  if (i.ended) return "the work has ended: is it done?";
  return i.plan ? `being worked on, ${i.plan.done} of ${i.plan.total} steps done` : SAYS.working;
}

async function send(body) {
  const mine = chat, no = ++sent;
  try {
    const got = (await api("/api/roadmap", { chat, ...body })).roadmap;
    if (mine !== chat || no !== sent) return true;
    map = got; trouble = ""; adding = null;
  } catch (e) { trouble = e.message; }
  paint();
  return !trouble;
}

/** "Work on this": to the chat that has its plan, else a new chat with an ordinary plan for this one. */
async function work(i) {
  if (i.plan?.open && hands.open(i.plan.chat)) return true;
  try { await hands.begin(project, `Let's do "${i.name}" from the roadmap`); trouble = ""; } catch (e) { trouble = e.message; }
  paint();
  return !trouble;
}
const tools = { send, work, open: (id) => hands.open(id), trouble: () => trouble, item: (id) => map.items.find((i) => i.id === id) };

/** null = as he left it; empty it is folded. */
const wide = () => map.on || adding !== null || map.items.length > 0 && localStorage.getItem(KEY) !== "no";

function row(i) {
  return h("button", { type: "button", class: `road-row ${i.state}${i.ended ? " ended" : ""}`, "data-k": "r" + i.id, title: `${i.name}: ${stands(i)}\n\n${i.words.join("\n\n")}`, onclick: () => card.open(i.id, tools) },
    h("span", { class: "plan-mark", "aria-hidden": "true" }, SIGN[i.state]), h("span", { class: "plan-what" }, i.name),
    i.ended ? h("span", { class: "road-ask" }, "done?") : i.plan && i.state === "working" ? h("span", { class: "plan-count" }, `${i.plan.done}/${i.plan.total}`) : h("span", { class: "road-state" }, i.state === "working" ? "in work" : i.state));
}

function paint() {
  const el = $("roadmap"), none = project === null || project === undefined;
  el.classList.toggle("hidden", none && !map.on);
  card.again(tools);
  if (none && !map.on) { el.replaceChildren(); return; }
  if (adding !== null && el.querySelector("textarea")) return;      // he is typing: nothing moves under his hands
  const left = map.items.filter((i) => LEFT.includes(i.state)), past = map.items.filter((i) => !LEFT.includes(i.state)), shown = wide();
  const focus = el.contains(document.activeElement) ? document.activeElement.dataset.k : null, top = el.querySelector(".road-list")?.scrollTop || 0;
  const flip = () => { localStorage.setItem(KEY, shown ? "no" : "yes"); adding = !shown && !map.items.length ? "" : null; clear(el); paint(); };
  el.replaceChildren(...[
    h("button", { type: "button", class: "plan-head", "data-k": "road", "aria-expanded": String(shown), title: "Big things for later, in your words. Say \"let's build a roadmap\" in the chat, or \"put this on the roadmap\".", onclick: flip },
      h("b", {}, "Roadmap"), h("span", { class: "plan-where" }, map.items.length ? "" : "empty"), h("span", { class: "plan-count" }, map.items.length ? `${left.length} open` : ""), h("span", { "aria-hidden": "true" }, shown ? "▾" : "▸")),
    map.on ? h("div", { class: "plan-wait", title: "What you write goes on the roadmap. No work begins until you say \"that's all\" or choose one." }, h("span", {}, none ? "Choose a project above" : "Only collecting"), h("button", { type: "button", class: "btn small", "data-k": "end", onclick: () => send({ do: "end" }) }, "That's all")) : "",
    trouble ? h("div", { class: "warn small", role: "alert" }, trouble) : "",
    shown && !none ? h("div", { class: "road-list" }, left.map(row),
      past.length ? h("button", { type: "button", class: "plan-link", "data-k": "past", "aria-expanded": String(old), onclick: () => { old = !old; paint(); } }, `${old ? "▾" : "▸"} ${past.length} done or dropped`) : "", old ? past.map(row) : "",
      adding === null ? h("button", { type: "button", class: "plan-link", "data-k": "add", onclick: () => { adding = ""; paint(); } }, "+ Add an idea")
        : addBox({ ask: "What do you want one day?", value: adding, typed: (t) => { adding = t; }, add: (text) => { adding = text; clear(el); send({ do: "add", text }); }, stop: () => { adding = null; clear(el); paint(); } })) : "",
  ].filter(Boolean));
  const list = el.querySelector(".road-list");
  if (list) list.scrollTop = top;
  if (adding !== null) el.querySelector("textarea")?.focus();
  else if (focus) [...el.querySelectorAll("[data-k]")].find((x) => x.dataset.k === focus)?.focus({ preventScroll: true });
}
const clear = (el) => el.replaceChildren();
