// The Plan panel beside the chat: what the job is, where it stands, and his corrections (core/trail_view.py, web/api_trail.py).
import { api, h, $ } from "./api.js";
import * as steps from "./stack_panel.js";       // the list of the way "stack"

const EVERY = 2000;
const MARK = { done: "✓", dropped: "✕", "a part is missing": "○", "changed, not shown yet": "○" };
const short = (n) => (n >= 1e3 ? (n / 1e3).toFixed(n >= 1e5 ? 0 : 1) + "k" : String(n));

let chat = "", busy = false;         // which chat is on the screen, and is it being worked in
let plan = null, drawn = "", seenNow = null;
let picked = null;                   // the step that is open
let writing = null;                  // { id, text }: the step whose words he changes; id "add" = a new one
let trouble = "", asked = 0, timer = null;
let folded = false, wholeJob = false, more = false;
try { folded = localStorage.getItem("plan-panel") === "0"; } catch { /* not remembered */ }

/** Called by the chat page: another chat, or the work in this one began or ended. */
export function show(id, working) {
  if (id !== chat) { plan = null; drawn = ""; picked = writing = seenNow = null; trouble = ""; wholeJob = more = false; steps.forget(); paint(); }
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
      const got = (await api("/api/trail?chat=" + encodeURIComponent(id))).plan;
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
    const got = (await api("/api/trail", { chat: id, ...body })).plan;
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
      h("div", { class: "plan-where" + (plan.running ? " on" : ""), role: "status" }, where()),
      h("div", { class: "plan-list" }, plan.kind === "stack" ? steps.list(plan, hands) : plan.items.map(row)),
      writing?.id === "add" ? editor("Add", (what) => send({ do: "add", what }))
        : h("button", { type: "button", class: "plan-link", "data-k": "add", onclick: () => write("add", "") }, "+ Add a step"),
      plan.waiting ? h("div", { class: "plan-quiet" }, plan.running ? "Your changes reach the worker at its next step." : "Your changes are kept for when the work goes on.") : "",
      notes()),
    chatBar() || "",
  ];
}

/** What the other list needs of this panel. */
const hands = { send, write, editor, again, picked: () => picked, pick: (id) => { picked = id; writing = null; trouble = ""; again(); }, writing: () => writing };

function where() {
  if (plan.kind === "stack") return plan.open && !plan.running ? "Not running. It stopped at the marked step." : plan.where;
  const now = plan.items.find((i) => i.now);
  if (!now) return plan.items.every((i) => i.state === "done" || i.state === "dropped") ? "Everything is done." : "";
  if (plan.stack.length) {
    const back = plan.items.find((i) => i.id === plan.interrupted);
    return `${plan.running ? "On" : "Stopped on"} a side trip${back ? `, then back to: ${back.short}` : ""}`;
  }
  return plan.running ? "Working" : "Not running. It stopped at the marked step.";
}

function word(i) {
  if (i.now) return i.stands === "open" ? "now" : `now, ${i.stands}`;
  if (i.waiting) return "waits for the side trip";
  if (i.state === "done") return i.sure ? "" : "done, but nothing showed that it works";
  return i.state === "open" ? "" : i.state;
}

function row(i) {
  const isOpen = picked === i.id;
  const state = i.now ? "now" : i.state === "done" || i.state === "dropped" ? i.state : i.state === "open" ? "open" : "half";
  const said = [word(i), i.pending ? "your change" : ""].filter(Boolean).join(" · ");
  return h("div", { class: `plan-row ${state}${i.trip ? " trip" : ""}${isOpen ? " picked" : ""}`, style: `--level:${Math.min(i.level, 4)}` },
    h("button", { type: "button", class: "plan-step", "data-k": "s" + i.id, "aria-expanded": String(isOpen), "aria-current": i.now ? "step" : null,
      onclick: () => { picked = isOpen ? null : i.id; writing = null; trouble = ""; again(); } },
      h("span", { class: "plan-mark", "aria-hidden": "true" }, i.now ? "▶" : MARK[i.state] || "○"),
      h("span", { class: "plan-text" }, h("span", { class: "plan-what" }, i.trip ? "Side trip: " : "", isOpen ? i.what : i.short), said ? h("span", { class: "plan-word" }, said) : "")),
    isOpen ? details(i) : "");
}

function details(i) {
  if (writing?.id === i.id) return h("div", { class: "plan-more" }, editor("Save", (what) => send({ do: "edit", item: i.id, what })),
    !i.trip && i.state === "done" ? h("div", { class: "plan-quiet" }, "With new words the step is open again.") : "");
  const over = i.state === "done" || i.state === "dropped";
  const button = (text, act, k) => h("button", { type: "button", class: "btn small", "data-k": k, onclick: act }, text);
  const line = (label, text) => (text ? h("div", {}, h("span", { class: "plan-label" }, label + ":"), " ", text) : "");
  return h("div", { class: "plan-more" },
    line("Done when", i.done_when),
    i.proof ? line("Proof", i.proof) : over && i.result ? "" : i.trip ? "" : h("div", { class: "muted" }, "No proof yet."),
    i.trip ? [line("Cause", i.why), line("Mended by", over ? i.result : ""), line("Learnt", i.learnt)] : i.proof ? "" : line("Result", i.result),
    h("div", { class: "plan-buttons" }, button("Edit", () => write(i.id, i.what), "edit"),
      over ? button("Open again", () => send({ do: "reopen", item: i.id }), "reopen")
        : [button("Done", () => send({ do: "done", item: i.id }), "done"), button("Drop", () => send({ do: "drop", item: i.id }), "drop")]));
}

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

function notes() {
  const look = plan.last_look;
  if (!plan.learnt.length && !look) return "";
  return h("details", { class: "plan-notes", open: more, ontoggle: (e) => { more = e.currentTarget.open; } },
    h("summary", { "data-k": "notes" }, plan.learnt.length ? `Learnt on the way (${plan.learnt.length})` : "Last check"),
    plan.learnt.length ? h("ul", {}, plan.learnt.map((x) => h("li", {}, x))) : "",
    look ? h("div", { class: "plan-quiet" }, `Last check, after action ${look.after}: ${look.text}`) : "");
}

function chatBar() {
  const c = plan.chat;
  if (c?.tokens == null || !c.window) return "";
  const full = Math.round(c.part * 100);
  return h("div", { class: "plan-foot", title: `${c.tokens.toLocaleString()} of ${c.window.toLocaleString()} tokens. At ${Math.round(c.tidy_at * 100)}% the app puts old parts away; the plan stays.` },
    h("div", { class: "plan-foot-line" }, h("span", {}, "The worker's chat"), h("span", {}, `${short(c.tokens)} of ${short(c.window)}`)),
    h("div", { class: "plan-bar", role: "meter", "aria-label": "How full the worker's chat is", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": full }, h("i", { style: `width:${full}%` })),
    plan.clips ? h("div", { class: "plan-quiet" }, `Tidied up ${plan.clips === 1 ? "once" : plan.clips + " times"}`) : "");
}
