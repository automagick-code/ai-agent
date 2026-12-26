// The Plan panel beside the chat: what the job is, its steps, where the work is now, and what he changes in it (core/plan_view.py, web/api_plan.py). It is there as soon as a chat has steps.
import { api, h, $ } from "./api.js";
import * as steps from "./plan_steps.js";

const EVERY = 2000;
const short = (n) => (n >= 1e3 ? (n / 1e3).toFixed(n >= 1e5 ? 0 : 1) + "k" : String(n));

let chat = "", busy = false;         // which chat is on the screen, and is it being worked in
let plan = null, drawn = "", seenNow = null;
let picked = null;                   // the step that is open
let writing = null;                  // { id, text }: the step whose words he changes; id "add" = a new one
let trouble = "", asked = 0, timer = null;
let folded = false, wholeJob = false;
try { folded = localStorage.getItem("plan-panel") === "0"; } catch { /* not remembered */ }

let speak = () => {};
/** say(text) sends a message of his into the chat. */
export const speaks = (say) => { speak = say; };

/** Called by the chat page: another chat, or the work in this one began or ended. */
export function show(id, working) {
  if (id !== chat) { plan = null; drawn = ""; picked = writing = seenNow = null; trouble = ""; wholeJob = false; steps.forget(); paint(); }
  chat = id;
  busy = working;
  read();
}

const onScreen = () => !document.hidden && !$("view-chat").classList.contains("hidden");

async function read() {
  clearTimeout(timer);
  const mine = ++asked, id = chat;
  if (id && onScreen()) {
    try {
      const got = (await api("/api/plan?chat=" + encodeURIComponent(id))).plan;
      if (mine !== asked) return;                       // another chat, or a correction was sent meanwhile
      plan = got;
      paint();
    } catch { if (mine !== asked) return; /* what is on the screen stays, next time */ }
  }
  if (busy || plan?.running) timer = setTimeout(read, EVERY);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) read(); });

async function send(body) {
  const id = chat;
  clearTimeout(timer);
  asked++;
  try {
    const got = (await api("/api/plan", { chat: id, ...body })).plan;
    if (id !== chat) return;
    plan = got;
    writing = null;
    trouble = "";
  } catch (e) {
    if (id !== chat) return;
    trouble = e.message;
  }
  drawn = "";
  paint();
  read();
}

function fold(value) {
  folded = value;
  try { localStorage.setItem("plan-panel", value ? "0" : "1"); } catch { /* not remembered */ }
  again();
  if (!value) read();
}
const again = () => { drawn = ""; paint(); };

function paint() {
  const el = $("planPanel");
  el.classList.toggle("hidden", !plan);
  if (!plan) { el.replaceChildren(); return; }
  if (writing && drawn) return;                 // he is typing: nothing moves under his hands
  const { at, ...rest } = plan;
  const key = JSON.stringify([rest, folded, picked, trouble]);
  if (key === drawn) return;
  drawn = key;
  const focus = el.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  const top = el.querySelector(".plan-body")?.scrollTop || 0;
  el.classList.toggle("folded", folded);
  el.replaceChildren(...(folded ? strip() : full()));
  const body = el.querySelector(".plan-body");
  if (body) body.scrollTop = top;
  if (writing) { el.querySelector(".plan-edit")?.scrollIntoView({ block: "nearest" }); const box = el.querySelector("textarea"); box?.focus(); box?.setSelectionRange(box.value.length, box.value.length); }
  else if (focus) [...el.querySelectorAll("[data-k]")].find((x) => x.dataset.k === focus)?.focus({ preventScroll: true });
  if (plan.now !== seenNow) { seenNow = plan.now; el.querySelector(".plan-row.now")?.scrollIntoView({ block: "nearest" }); }
}

const count = () => `${plan.done} of ${plan.total} done`;

function strip() {
  return [h("button", { type: "button", class: "plan-strip", "data-k": "fold", title: "Show the plan", "aria-label": `Show the plan, ${count()}`, onclick: () => fold(false) },
    h("span", { "aria-hidden": "true" }, "«"), h("b", {}, "Plan"), h("span", { class: "plan-count" }, `${plan.done}/${plan.total}`))];
}

function full() {
  const said = plan.said.join("\n\n");
  const long = said.length > 140 || said.includes("\n");
  return [
    h("div", { class: "plan-head" }, h("h2", {}, "Plan"), h("span", { class: "plan-count" }, count()),
      h("button", { type: "button", class: "icon-btn", "data-k": "fold", title: "Hide the plan", "aria-label": "Hide the plan", onclick: () => fold(true) }, "»")),
    trouble ? h("div", { class: "warn", role: "alert" }, trouble) : "",
    h("div", { class: "plan-body" },
      said ? h("div", { class: "plan-job" }, h("div", { class: "plan-label" }, "You asked for"),
        h("div", { class: "plan-said" + (long && !wholeJob ? " cut" : "") }, said),
        long ? h("button", { type: "button", class: "plan-link", "data-k": "job", onclick: () => { wholeJob = !wholeJob; again(); } }, wholeJob ? "Less" : "Show all") : "") : "",
      h("div", { class: "plan-where" + (plan.running ? " on" : ""), role: "status" }, plan.where),
      plan.held && !busy ? h("button", { type: "button", class: "btn small primary plan-go", "data-k": "goon", onclick: () => speak("go on") }, "Go on") : "",
      h("div", { class: "plan-list" }, steps.list(plan, hands)),
      writing?.id === "add" ? editor("Add", (what) => send({ do: "add", what }))
        : h("button", { type: "button", class: "plan-link", "data-k": "add", onclick: () => write("add", "") }, "+ Add a step"),
      plan.waiting ? h("div", { class: "plan-quiet" }, plan.running ? "The model sees your change before its next move." : "Your change is kept. The model sees it with your next message.") : ""),
    chatBar() || "",
  ];
}

/** What the other list needs of this panel. */
const hands = { chat: () => chat, until: { done: (got) => { plan = got; writing = null; trouble = ""; again(); }, again: () => again(), stop: () => { writing = null; trouble = ""; again(); }, fail: (text) => { trouble = text; again(); } },
  send, write, editor, again, picked: () => picked, pick: (id) => { picked = id; writing = null; trouble = ""; again(); }, writing: () => writing };

function write(id, text) { writing = { id, text }; trouble = ""; again(); }

function editor(yes, act) {
  const stop = () => { writing = null; trouble = ""; again(); };
  const go = () => { if (writing.text.trim()) act(writing.text.trim()); };
  const box = h("textarea", { rows: 2, "aria-label": "What is to be done", placeholder: "What is to be done?", oninput: (e) => { writing.text = e.target.value; },
    onkeydown: (e) => { if (e.key === "Escape") stop(); else if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } } });
  box.value = writing.text;
  return h("div", { class: "plan-edit" }, box, h("div", { class: "plan-buttons" },
    h("button", { type: "button", class: "btn small primary", onclick: go }, yes), h("button", { type: "button", class: "btn small", onclick: stop }, "Cancel")));
}

function chatBar() {
  const c = plan.chat;
  if (c?.tokens == null || !c.window) return "";
  const full = Math.round(c.part * 100);
  return h("div", { class: "plan-foot", title: `${c.tokens.toLocaleString()} of ${c.window.toLocaleString()} tokens. At ${Math.round(c.tidy_at * 100)}% the app clears it. The steps, their results and what you said stay, and the work goes on at the same step.` },
    h("div", { class: "plan-foot-line" }, h("span", {}, "Room used in the model's memory"), h("span", {}, `${short(c.tokens)} of ${short(c.window)}`)),
    h("div", { class: "plan-bar", role: "meter", "aria-label": "How full the model's memory is", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": full }, h("i", { style: `width:${full}%` })),
    plan.clears ? h("div", { class: "plan-quiet" }, `Cleared ${plan.clears === 1 ? "once" : plan.clears + " times"}, the place was kept`) : "");
}
