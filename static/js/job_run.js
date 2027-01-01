// THE CHAT OF A TIMED JOB (his word 12-31 21:03): every run is one card: what it found, the files it left, and all its steps folded, to be ticked off. While it runs, a card at the end of the chat says what it does and lets him look in.
// A run begins with an empty context; what stands here is only for him (core/job_runs.py).
import { api, h } from "./api.js";
import { does, rows as at_work, since } from "./working.js";
import { message, take } from "./reply.js";
import { render } from "./md.js";

const button = (text, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, text);
const when = (t) => new Date(t * 1000).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const leaf = (p) => String(p).split(/[\\/]/).pop();
const size = (n) => (n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n > 1000 ? `${Math.round(n / 1000)} KB` : `${n} bytes`);
let homes = {};                                        // job -> the chat its results stand in
let waits = {};                                        // job -> ids of its results that are not ticked off
let changed = () => {};
/** redraw: after something was ticked off, or new results came. */
export function start(redraw) { changed = redraw; dispatchEvent(new Event("job-results")); }
export function heard(jobs, at) { const now = JSON.stringify([jobs || {}, at || homes]); if (now !== JSON.stringify([waits, homes])) { waits = jobs || {}; homes = at || homes; changed(); } }
export const homeOf = (job) => homes[String(job)] || "";
/** Results that wait for him in this chat, of all jobs that belong to it. */
export const openIn = (chat) => Object.keys(homes).filter((j) => homes[j] === chat).reduce((n, j) => n + open(j), 0);
export const open = (job) => (waits[String(job)] || []).length;
const fresh = (r) => (waits[String(r.job)] || []).includes(r.id);
/** Ticks results off: one, or all of a job. */
export async function tick(ids) { const got = await api("/api/results", { seen: ids }); heard(got.jobs, got.homes); dispatchEvent(new Event("job-results")); }
export const tickAll = (job) => tick(waits[String(job)] || []);

export const items = (r) => (r.items?.length ? h("table", { class: "small job-items" }, h("tbody", {}, r.items.map((i) => h("tr", {}, h("td", {}, i.link ? h("a", { href: i.link, target: "_blank", rel: "noreferrer" }, i.what || i.link) : i.what), h("td", {}, h("b", {}, i.price)), h("td", { class: "muted" }, i.why))))) : "");

/** The files of a run. A table can be seen here. */
export function files(r) {
  if (!r.files) return "";                             // a run from before
  if (!r.files.length) return h("div", { class: "muted small" }, "This run made or changed no file.");
  return h("div", { class: "run-files" }, r.files.map((f, n) => {
    const under = h("div", {}), say = (e) => under.replaceChildren(h("div", { class: "small warn-text" }, e.message)), go = (what) => () => api("/api/jobfile", { do: what, result: r.id, n }).catch(say);
    const show = async () => {
      if (under.childElementCount) return under.replaceChildren();
      try { const d = await api("/api/jobfile", { do: "show", result: r.id, n }); under.replaceChildren(table(d)); } catch (e) { say(e); }
    };
    return h("div", {}, h("div", { class: "row run-file" }, h("span", { class: "grow", title: f.path }, h("b", {}, leaf(f.path)), h("span", { class: "muted small" }, ` ${f.new ? "new" : "changed"}, ${size(f.size)}`)),
      /\.(csv|tsv|xlsx)$/i.test(f.path) ? button("Show", show) : "", /\.(csv|tsv|xlsx|ods|docx|odt|pdf|md|txt|json|png|jpe?g|webp)$/i.test(f.path) ? button("Open", go("open")) : "", button("Folder", go("folder"))), under);
  }));
}
const table = (d) => h("div", { class: "run-table" }, d.rows.length ? h("table", { class: "small" }, h("tbody", {}, d.rows.map((r, n) => h("tr", {}, r.map((c) => h(n ? "td" : "th", {}, c)))))) : h("div", { class: "muted small" }, "The table is empty."),
  d.more ? h("div", { class: "muted small" }, `And ${d.more} more rows. "Open" shows all of them.`) : "");

/** What it did, fetched when it is unfolded; while it runs, more comes along. */
function steps(run, title, going = () => false) {
  const box = h("div", {});
  let m = null, view = null, n = 0, busy = false;
  const more = async () => {
    if (busy || !el.open) return;
    busy = true;
    try {
      const d = await api(`/api/jobrun?run=${encodeURIComponent(run)}&after=${n}`);
      if (!m) { m = { role: "assistant", content: "", parts: [], time: Date.now() }; view = message(m, {}); box.replaceChildren(view.el); }
      if (d.gone) return box.replaceChildren(h("div", { class: "muted small" }, "The steps are kept for 30 days. These are gone."));
      for (const ev of d.events) { if (ev.type === "error") m.error = ev.message; const p = take(m, ev); if (p && ev.at) p.time = ev.at * 1000; else if (p) p.time = 0; }
      n = d.n;
      if (!going()) m.done = m.done || Date.now();
      view.update();
    } catch (e) { box.replaceChildren(h("div", { class: "small warn-text" }, e.message)); } finally { busy = false; }
  };
  const el = h("details", { class: "small run-steps", ontoggle: more }, h("summary", {}, title), box);
  return { el, more };
}

/** One run that is over, as a message of the chat. Those he has ticked off are one line, a click opens it. */
const drawn = new Map();                               // the cards on the page: drawn again only when something changed, so that what he unfolded stays open
export function card(m, newest = false) {
  const now = fresh(m.run), key = `${now} ${newest}`, had = drawn.get(m.run.id);
  if (had?.key === key) return had.el;
  if (drawn.size > 200) drawn.clear();
  const el = made(m, newest, now);
  drawn.set(m.run.id, { key, el });
  return el;
}

function made(m, newest, now) {
  const r = m.run, took = r.began ? Math.max(1, Math.round((r.at - r.began) / 60)) : 0;
  const says = r.bad ? "did not work" : r.found === false ? "found nothing" : r.found ? "found something" : "done";
  const inside = [h("p", { class: r.bad ? "warn-text" : "" }, r.short), items(r), files(r),
    r.text && r.text !== r.short ? h("details", { class: "small" }, h("summary", {}, "All it wrote"), h("div", { class: "text md" }, ...render(r.text, { chat: true }))) : "",
    r.run ? steps(r.run, "What it did, step by step").el : "",
    now ? h("div", { class: "row" }, button("OK, seen", () => tick([r.id]), "primary")) : ""];
  return h("div", { class: "msg assistant" }, h("details", { class: "run-card", open: now || newest }, h("summary", {}, h("b", {}, when(r.began || r.at)), h("span", { class: "muted small" }, ` ${says}${took ? `, ${took} min` : ""}`), now ? h("span", { class: "job-new" }, "new") : ""), h("div", { class: "run-in" }, inside)));
}

/** What the model of this chat is told of the runs when he writes here: the newest whole, the others in a line. */
export const forModel = (m, newest) => (newest ? `[Result of the timed job, run of ${when(m.run.at)}]\n${m.content}${m.run.files?.length ? `\nFiles it made or changed: ${m.run.files.map((f) => f.path).join(", ")}` : ""}` : `[Result of the run of ${when(m.run.at)}] ${m.run.short}`);

/** Over the message box: "Run it now" for the jobs that belong to this chat (his word 12-31 22:28). */
let bar = { chat: null, jobs: [], at: 0, pressed: new Map() };
export async function runBar(box, chat) {
  if (bar.chat !== chat) { bar = { ...bar, chat, jobs: [], at: 0 }; drawBar(box); }
  if (Date.now() - bar.at > 15000) {
    bar.at = Date.now();
    try { const { jobs } = await api(`/api/timers/of?chat=${encodeURIComponent(chat || "")}`); if (bar.chat === chat) bar.jobs = jobs; } catch { /* the next look */ }
  }
  drawBar(box);
}
function drawBar(box) {
  const going = new Set(at_work().filter((r) => r.job).map((r) => String(r.job)));
  for (const [id, at] of bar.pressed) if (going.has(id) || Date.now() - at > 20000) bar.pressed.delete(id);
  const key = JSON.stringify([bar.jobs, [...going], [...bar.pressed.keys()]]);
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  box.replaceChildren(...bar.jobs.map((j) => { const id = String(j.id), busy = going.has(id), soon = bar.pressed.has(id);
    return h("button", { type: "button", class: "btn small", disabled: busy || soon, title: `${j.says}${j.on ? "" : ", switched off"}. Runs it once now, its times stay as they are.`, onclick: async () => { bar.pressed.set(id, Date.now()); drawBar(box); try { await api("/api/timers", { now: j.id }); } catch { bar.pressed.delete(id); } } },
      busy ? `${j.name} is running` : soon ? `${j.name} starts in a few seconds` : `\u25B6 Run ${j.name}`); }));
}

let now = null;                                        // the card of the run that is going on: { chat, el, say, more }
/** At the end of the chat that is shown: what its job does right now. Called again and again. */
export function live(box, chat) {
  const r = at_work().find((x) => x.home && x.home === chat);
  if (!r) { now?.el.remove(); now = null; return; }
  if (now?.chat !== r.chat) {
    now?.el.remove();
    const say = h("span", { class: "grow" }), runs = r.state !== "wait", inner = runs ? steps(r.chat, "Look inside", () => true) : null;
    now = { chat: r.chat, say, more: inner?.more, el: h("div", { class: "msg assistant" }, h("div", { class: "run-card run-live" }, h("div", { class: "row" }, say, button("Stop", () => api("/api/working", { stop: r.chat }).catch(() => {}))), inner?.el || "")) };
  }
  now.say.replaceChildren(h("b", { class: r.state === "works" ? "shine" : "" }, r.state === "works" ? "Running now" : "Waiting"), h("span", { class: "muted small" }, ` ${r.state === "works" ? r.doing || "working" : does(r)}, ${since(r.since)}`));
  if (box.lastElementChild !== now.el) box.append(now.el);
  now.more?.();
}
