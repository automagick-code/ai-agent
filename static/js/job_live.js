// A RUN OF A TIMED JOB IS A NORMAL CHAT (his word 01-01 15:22): it stands open in its chat while it works, scrolls like every answer, takes what he writes, and folds when it is over (core/job_runs.py keeps what happens).
import { api, h } from "./api.js";
import { askBox } from "./askbox.js";
import { message, take } from "./reply.js";
import { does, rows as at_work, since } from "./working.js";

export const mark = (name, text, more = "") => h("div", { class: "run-mark" }, h("b", {}, name), h("span", { class: "muted small" }, ` ${text} `), more);
const extra = { ask: (m) => { const c = askBox(m.ask, async (ok, note, change, keep, later) => { const id = m.ask.id; delete m.ask; c.remove(); try { await api("/api/agent/approve", { id, ok, note, change, keep, later }); } catch (e) { m.error = e.message; } }); return c; } };
let touched = 0;
for (const what of ["pointerdown", "pointermove", "wheel", "keydown"]) addEventListener(what, () => { touched = Date.now(); }, { passive: true, capture: true });
const here = () => !document.hidden && document.hasFocus() && Date.now() - touched < 180000;

/** The run as messages: the model's, and between them what he wrote. more(): fetches what is new, true when something came. */
function talk(run, going) {
  const box = h("div", { class: "run-talk" });
  let m = null, view = null, n = 0, busy = false;
  const begin = (at = 0) => { m = { role: "assistant", content: "", parts: [], time: going ? Date.now() : at * 1000 }; view = message(m, extra); box.append(view.el); };
  const more = async () => {
    if (busy) return false;
    busy = true;
    try {
      const d = await api(`/api/jobrun?run=${encodeURIComponent(run)}&after=${n}${going && here() ? "&here=1" : ""}`);
      if (d.gone) { box.replaceChildren(h("div", { class: "muted small" }, "The steps are kept for 30 days. These are gone.")); return false; }
      if (!m) begin();
      for (const ev of d.events) {
        if (ev.type === "said") {                     // his words: what it wrote so far stays above, it goes on below
          if (m.parts.length) Object.assign(m, { done: (ev.at || 0) * 1000 || Date.now(), ended: "went on below" }); else view.el.remove();
          view.update();
          box.append(message({ role: "user", content: ev.text, time: ev.at ? ev.at * 1000 : 0 }, extra).el);
          begin(ev.at);
          continue;
        }
        if (ev.type === "error") m.error = ev.message;
        const p = take(m, ev);
        if (p) p.time = ev.at ? ev.at * 1000 : going ? p.time : 0;
      }
      const ask = d.ask && !d.over ? d.ask : null, news = d.events.length > 0 || ask?.id !== m.ask?.id;
      if (ask?.id !== m.ask?.id) { if (ask) m.ask = ask; else delete m.ask; }
      n = d.n;
      if (d.over) m.done ||= Date.now();
      view.update();
      return news;
    } catch (e) { if (!going) box.replaceChildren(h("div", { class: "small warn-text" }, e.message)); return false; } finally { busy = false; }
  };
  return { box, more };
}

const open = new Set();                                // runs whose steps are unfolded: he opened them, or he was reading in them when the run ended
const talks = new Map();                               // run -> its talk. The same elements go from the running job into the card of its result and into each new drawing of the chat: what he reads stays under his eyes (his word 01-01 23:47)
function talkOf(run, going) {
  if (!talks.has(run)) { if (talks.size > 12) talks.delete(talks.keys().next().value); talks.set(run, talk(run, going)); }
  return talks.get(run);
}
export const lookedAt = (run) => open.has(run);
/** The steps of a run that is over. Opened, they read like a normal chat; the line that shuts them stays at the top of the window. */
export function steps(run, at_once = false) {
  const kept = talks.has(run), { box, more } = talkOf(run, false), el = h("details", { class: "run-steps", ontoggle: () => { el.firstChild.textContent = el.open ? "Close the steps" : "What it did, step by step"; if (el.open) open.add(run); else open.delete(run); if (el.open && !box.childElementCount) more(); if (!el.open && el.getBoundingClientRect().top < (el.closest("#messages")?.getBoundingClientRect().top || 0) + 60) el.previousElementSibling?.scrollIntoView({ block: "start" }); } }, h("summary", { class: "small" }, "What it did, step by step"), box);
  el.open = at_once;
  if (kept) { el.firstChild.textContent = at_once ? "Close the steps" : "What it did, step by step"; if (at_once) more(); }      // what came in the last moment
  return el;
}

/** The run that works for this chat right now: what he writes goes to it. One that still waits for its time takes nothing. */
export const going = (chat) => at_work().find((r) => chat && r.home === chat && r.state !== "wait");
export const stop = (r) => api("/api/working", { stop: r.chat }).catch(() => {});
export const doing = (r) => `${r.name}: ${r.state === "works" ? r.doing || "working" : does(r)}, ${since(r.since)}`;

let now = null, hooks = { grew() {}, ended() {}, has: () => false, reads: () => false };      // the run that is shown: { chat, el, say, more }
export function start(given) { hooks = given; setInterval(tick, 300); }
async function tick() { if (now?.more && now.el.isConnected && !document.hidden && await now.more()) hooks.grew(); }

/** At the end of the chat that is shown: the run that goes on, or that waits for its turn. Called again and again. */
export function live(box, chat) {
  const r = at_work().find((x) => chat && x.home === chat);
  if (now && (now.home !== chat || (r && r.chat !== now.chat))) { now.el.remove(); now = null; }
  if (!r) {
    if (!now) return;
    if (!now.over) { now.over = Date.now(); if (hooks.reads()) open.add(now.chat); now.more?.(); hooks.ended(); }
    if (hooks.has(now.chat) || !now.more || Date.now() - now.over > 30000) { now.el.remove(); now = null; } else if (box.lastElementChild !== now.el) box.append(now.el);      // until its result is there
    return;
  }
  if (!now) {
    const say = h("span", { class: "muted small" }), run = r.state === "wait" ? null : talkOf(r.chat, true);
    now = { chat: r.chat, home: chat, say, more: run?.more, el: h("div", { class: "msg assistant run-now" }, h("div", { class: "run-mark" }, h("b", {}, r.name), say, run ? "" : h("button", { type: "button", class: "btn small", onclick: () => stop(r) }, "Leave it out")), run?.box || "") };
  }
  now.say.textContent = now.more ? ` began ${new Date(r.since * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}. What you write now goes to this job. ` : ` ${does(r)} `;
  if (box.lastElementChild !== now.el) { box.append(now.el); hooks.grew(); }
}
