// The plan beside the chat: thin rows, one for each step; a click opens the card of a step (plan_card.js). core/plan_view.py, web/api_plan.py.
import { api, h, $ } from "./api.js";
import { addBox } from "./plan_add.js";
import { single, title } from "./plan_go.js";
import * as steps from "./plan_steps.js";
import * as card from "./plan_card.js";
import * as meter from "./ctxmeter.js";
import { asks } from "./waiting.js";

const EVERY = 2000;
let chat = "", busy = false;         // which chat is on the screen, and is it being worked in
let looked = false;                  // has the app said whether this chat has a plan
let plan = null, drawn = "", seenNow = null, picked = null, adding = null, trouble = "", asked = 0, timer = null;
let speak = () => {};
/** say(text) sends a message of his into the chat. */
export const speaks = (say) => { speak = say; };

/** Called by the chat page: another chat, or the work in this one began or ended. */
export function show(id, working) {
  if (id !== chat) { plan = null; drawn = ""; picked = adding = seenNow = null; trouble = ""; looked = !id; steps.forget(); card.close(); meter.chat(null); paint(); }
  chat = id;
  busy = working;
  read();
}

/** In words, for reading aloud: how far the plan of this chat is. */
export function far() {
  const now = plan?.items.find((i) => i.now) || plan?.items.find((i) => i.path);
  return plan && plan.total > 1 ? `${plan.done} of ${plan.total} steps are done.${now ? ` Now: ${title(now)}.` : ""}` : "";
}

const onScreen = () => !document.hidden && !$("view-chat").classList.contains("hidden");

async function read() {
  clearTimeout(timer);
  const mine = ++asked, id = chat;
  if (id && onScreen()) {
    try {
      const got = (await api("/api/plan?chat=" + encodeURIComponent(id))).plan;
      if (mine !== asked) return;                       // another chat, or a change was sent meanwhile
      plan = got;
      looked = true;
      paint();
    } catch { if (mine !== asked) return; /* what is on the screen stays, next time */ }
  }
  if (busy || plan?.running || plan?.held) timer = setTimeout(read, busy || plan?.running ? EVERY : 5 * EVERY);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) read(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && picked && !document.querySelector("dialog[open]")) pick(picked); });

/** One change of his. true = it was taken. */
async function send(body) {
  const id = chat;
  let ok = false;
  clearTimeout(timer);
  asked++;
  try {
    const got = (await api("/api/plan", { chat: id, ...body })).plan;
    if (id !== chat) return false;
    plan = got; trouble = ""; adding = null; ok = true;
  } catch (e) { if (id !== chat) return false; trouble = e.message; }
  again();
  read();
  return ok;
}
const again = () => { drawn = ""; paint(); };
const pick = (id) => { picked = picked === id ? null : id; trouble = ""; again(); };

const hands = { send, pick, again, asks: () => asks(chat), chat: () => chat, plan: () => plan, picked: () => picked, trouble: () => trouble, busy: () => busy, go: () => speak("go on"),
  took: (got) => { plan = got; trouble = ""; again(); }, fail: (text) => { trouble = text; again(); } };

function paint() {
  const el = $("planPanel"), now = plan?.items.find((i) => i.now) || plan?.items.find((i) => i.path);
  $("planLine").replaceChildren(...(plan ? [h("span", { class: "plan-mark" }, plan.held ? "‖" : plan.running ? "▶" : "·"), h("span", { class: "plan-what" }, now ? title(now) : plan.where), h("span", { class: "plan-count" }, `${plan.done}/${plan.total}`), h("span", { "aria-hidden": "true" }, "▾")]
    : [h("span", { class: "plan-what" }, "Project and plan"), h("span", { "aria-hidden": "true" }, "▾")]));
  $("planGrip").classList.toggle("held", Boolean(plan?.held));
  meter.chat(plan?.chat || null);
  if (!plan) { el.replaceChildren(looked ? h("div", { class: "plan-quiet plan-none" }, busy ? "No steps so far." : "No plan yet. To get one, write in the chat what you want and add the word \"plan\". Its steps then show here.") : ""); card.close(); return; }
  if (picked && picked !== "job" && !plan.items.some((i) => i.id === picked)) picked = null;
  card.paint(hands);
  if (adding !== null && drawn) return;           // he is typing: nothing moves under his hands
  const { at, chat: room, ...rest } = plan, key = JSON.stringify([rest, picked, trouble, adding !== null, busy, asks(chat)]);
  if (key === drawn) return;
  drawn = key;
  const focus = el.contains(document.activeElement) ? document.activeElement.dataset.k : null, top = el.querySelector(".plan-list")?.scrollTop || 0;
  el.replaceChildren(...full().flat().filter(Boolean));
  const list = el.querySelector(".plan-list");
  list.scrollTop = top;
  if (adding !== null) el.querySelector("textarea")?.focus();
  else if (focus) [...el.querySelectorAll("[data-k]")].find((x) => x.dataset.k === focus)?.focus({ preventScroll: true });
  if (plan.now !== seenNow) { seenNow = plan.now; el.querySelector(".plan-row.now")?.scrollIntoView({ block: "nearest" }); }
}

function full() {
  const wait = plan.held && !busy;
  return [
    h("button", { type: "button", class: "plan-head" + (picked === "job" ? " picked" : ""), "data-k": "job", title: `You asked for: ${plan.said.join("\n\n")}`, onclick: () => pick("job") },
      h("b", {}, "Plan"), h("span", { class: "plan-where", role: "status" }, plan.held || asks(chat) ? "waiting" : plan.running ? "working" : plan.open ? "paused" : "ended"), h("span", { class: "plan-count" }, `${plan.done}/${plan.total}`)),
    wait ? h("div", { class: "plan-wait", title: plan.where }, h("span", {}, plan.where), h("button", { type: "button", class: "btn small primary", "data-k": "goon", onclick: () => speak("go on") }, "Go on")) : "",
    trouble && !picked ? h("div", { class: "warn small", role: "alert" }, trouble) : "",
    h("div", { class: "plan-list" }, steps.list(plan, hands),
      adding === null ? h("button", { type: "button", class: "plan-link", "data-k": "add", onclick: () => { adding = ""; again(); } }, "+ Add a step") : newStep()),
    plan.waiting && !plan.running ? h("div", { class: "plan-quiet" }, "Changed. It counts from your next message on.") : "",
  ];
}

/** At the end of the plan. With one goal only, which is not shown, it goes under that one: beside it the goal would appear and every number change. */
function newStep() {
  const goal = single(plan), item = goal && steps.LEFT.includes(goal.stands) ? goal.id : undefined;
  return addBox({ ask: "What is to be done?", value: adding, typed: (text) => { adding = text; }, add: (what) => send({ do: "add", item, what }), stop: () => { adding = null; again(); } });
}
