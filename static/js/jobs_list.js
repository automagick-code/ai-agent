// The list on the page "Timed jobs" (core/timers.py, core/job_form.py): one card for each job, one group for each project. In sight: name, a plain sentence, when, what it found last. The long text for the model is folded.
import { api, h } from "./api.js";
import { ask, choose, askText } from "./dialog.js";
import { does, since } from "./working.js";
import { info } from "./opts.js";
import { modelPick } from "./model_pick.js";

const open = new Set();                                                    // cards he has unfolded
const day = (at) => new Date(at * 1000).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const KIND = { remind: "Reminder", day: "The summary of the day", check: "Check without the model", watch: "Watches", work: "The model does it" };
const button = (text, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, text);
const leaf = (path) => String(path).split(/[\\/]/).filter(Boolean).pop() || "";

/** d: what /api/timers gave; send(body) -> true; course(row): the values of a watch; go(page, job): another page. */
export function jobsList(d, send, course, go, tell) {
  const groups = new Map();
  for (const r of d.rows) { const key = r.project || (r.folder ? leaf(r.folder) : ""); groups.set(key, [...(groups.get(key) || []), r]); }
  const several = groups.size > 1 || ![...groups.keys()].every((k) => !k);
  return [...d.twins.map((ids) => twins(d, ids, send)),
    ...(d.rows.length ? [...groups].map(([name, rows]) => h("div", {}, several ? h("h2", { class: "job-group" }, name ? `Project: ${name}` : "Without a project") : "", h("div", { class: "perm-card" }, rows.map((r) => card(d, r, send, course, go, tell))))) : [h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, "None yet."))])];
}

function twins(d, ids, send) {
  const rows = d.rows.filter((r) => ids.includes(r.id));
  return h("div", { class: "note job-twins" }, h("span", { class: "grow" }, `\u201c${rows[0].name}\u201d stands here ${rows.length} times, for ${rows.flatMap((r) => r.times).sort().join(", ")}. It can be one job with all these times.`), button("Join them", () => send({ join: ids }), "primary"));
}

const last = (r) => (!r.last ? "Has not run yet." : `${r.last.bad ? "It did not work" : r.last.found === false ? "Nothing found" : r.last.found ? "Found something" : "Done"}: ${r.last.short}`);

function card(d, r, send, course, go, tell) {
  const edit = (more) => send({ edit: { id: r.id, ...more } }), next = d.rows.find((x) => x.id === r.next_job);
  const when = `${r.says[0].toUpperCase()}${r.says.slice(1)}. ${r.on ? `Next: ${day(r.next)}.` : "Switched off."}`;
  return h("details", { class: `job-card${r.on ? "" : " off"}`, open: open.has(r.id), ontoggle: (e) => { if (e.target.open) open.add(r.id); else open.delete(r.id); } },
    h("summary", {}, h("div", { class: "grow" }, h("b", {}, r.name), h("div", { class: "small" }, r.about || (r.do === "work" ? h("span", { class: "muted" }, "No explanation yet. Open it and press \"Explain it\".") : KIND[r.do])),
      h("div", { class: "muted small" }, when), r.now ? h("div", { class: "small job-now" }, h("b", {}, "Now: "), `${does(r.now)}, ${since(r.now.since)}`) : "", r.last || r.do === "work" ? h("div", { class: `small${r.last?.bad ? " warn-text" : ""}` }, h("span", { class: "muted" }, r.last ? `Last time, ${day(r.last.at)}: ` : ""), last(r)) : "", r.do === "watch" ? course(r) : "")),
    h("div", { class: "job-in" },
      h("div", { class: "row" }, button("Do it now", () => send({ now: r.id })), button("All its results", () => go("results", r.id)), r.do === "work" && r.shows !== "none" ? button("Open its chat", () => dispatchEvent(new CustomEvent("job-chat", { detail: { job: r.id, name: r.name } }))) : "", button(r.on ? "Switch off" : "Switch on", () => send({ switch: { id: r.id, on: !r.on } })),
        r.do === "work" ? button("Explain it", async (e) => { e.target.disabled = true; e.target.textContent = "The model reads it\u2026"; await send({ explain: r.id }); }) : "",
        r.do === "work" ? button("Use it for something else", async () => { const name = await askText("A name for the second one, for example: Used monitors"); if (name && await send({ again: { id: r.id, name } })) tell("Made, and switched off. Fill in its fields, then switch it on."); }) : "",
        button("Delete", async () => await ask(`Delete the job "${r.name}"?`, "Delete") && send({ remove: r.id }))),
      r.do === "work" ? fields(r, edit) : "", r.daily ? times(r, edit) : "", r.do === "work" ? phone(d, r, edit) : "",
      r.do === "work" ? line("Max minutes", "A run is stopped after this. One that hangs holds up the other jobs and keeps its tab open. 0: never.", h("input", { type: "number", min: 0, max: 1440, value: r.longest, "aria-label": "Max minutes", onchange: (e) => edit({ longest: e.target.value || 0 }) })) : "",
      r.do === "work" ? line("Model", "Loaded before the job begins. Afterwards the one from before comes back.", modelPick(d.models, r.model, (v) => edit({ model: v }))) : "",
      r.do === "work" ? line("Results go to", { own: "A chat with the job's name opens in the list by itself, and stays until you have pressed \"OK, seen\".", made: "They come into this chat, each run as one card.", none: "No chat opens. You find them under Jobs, Results." }[r.shows], h("select", { "aria-label": "Results go to", onchange: (e) => edit(e.target.value.startsWith("chat:") ? { in_chat: e.target.value.slice(5) } : { shows: e.target.value }) }, d.shows.filter(([v]) => v !== "made" || r.shows === "made" && !d.chats.some((c) => c.id === r.chat)).map(([v, t]) => h("option", { value: v, selected: v === r.shows }, t)), h("optgroup", { label: "In this chat" }, d.chats.map((c) => h("option", { value: `chat:${c.id}`, selected: r.shows === "made" && c.id === r.chat }, c.title || "A chat"))))) : "",
      r.do === "work" ? line("Next job", "It gets what this one found.", h("select", { "aria-label": "Next job", onchange: (e) => edit({ next_job: e.target.value ? Number(e.target.value) : "", next_when: r.next_when }) }, [["", "None"], ...d.rows.filter((x) => x.id !== r.id && x.do === "work").map((x) => [x.id, x.name])].map(([v, t]) => h("option", { value: v, selected: v === (r.next_job || "") }, t))),
        next ? h("select", { "aria-label": "When", onchange: (e) => edit({ next_job: r.next_job, next_when: e.target.value }) }, [["always", "every time"], ["found", "only when it found something"]].map(([v, t]) => h("option", { value: v, selected: v === r.next_when }, t))) : "") : "",
      r.offers ? pages(r, edit, send) : "", name(r, edit), text(r, edit)));
}

const line = (title, help, ...control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, title, help ? info(help) : ""), h("span", { class: "answer-wrap" }, control));

/** What he can change without the model, to use the job for something else. */
function fields(r, edit) {
  const rows = r.fields.map((f) => ({ ...f })), save = () => edit({ fields: rows });
  return h("div", { class: "job-fields" }, h("b", { class: "small" }, "What it works with"), h("div", { class: "muted small" }, rows.length ? "Change it here. It counts from the next run, and before what the job's own text says." : "Nothing to fill in yet. \"Explain it\" suggests fields, or add one."),
    rows.map((f, i) => h("div", { class: "row" }, h("span", { class: "job-field" }, f.name), h("input", { class: "grow", value: f.value, "aria-label": f.name, placeholder: "as the job says", onchange: (e) => { f.value = e.target.value; save(); } }), h("button", { type: "button", class: "link", "aria-label": `Take ${f.name} away`, onclick: () => { rows.splice(i, 1); save(); } }, "\u00d7"))),
    h("button", { type: "button", class: "link small", onclick: async () => { const n = await askText("What can be filled in? For example: Highest price"); if (n) { rows.push({ name: n, value: "" }); save(); } } }, "Add a field"));
}

/** The pages with offers the app looks at by itself before the model begins (core/offers.py). */
function pages(r, edit, send) {
  const o = r.offers, pick = h("select", { "aria-label": "Page memory", onchange: (e) => edit({ remember: e.target.value === "yes" }) }, [["yes", "Yes"], ["no", "No"]].map(([v, t]) => h("option", { value: v, selected: (v === "yes") === r.remember }, t)));
  return h("div", {}, line("Page memory", "The app compares each page with the last run, and the model gets only what changed. Pages with offers are looked at before the model begins. It learns them from the first run.", pick),
    r.remember && (o.places.length || o.offers || o.pages) ? h("details", { class: "small job-pages" }, h("summary", {}, `${o.places.length} ${o.places.length === 1 ? "page" : "pages"}, with offers, ${o.offers} offers, ${o.pages} other pages remembered`),
      o.places.map((p) => h("div", { class: "row" }, h("a", { class: "grow", href: p.url, target: "_blank", rel: "noreferrer" }, p.url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 90)), h("span", { class: p.bad ? "warn-text" : "muted" }, p.bad ? `not read: ${p.bad}` : `${p.n} offers, ${day(p.at)}`),
        h("button", { type: "button", class: "link", "aria-label": "Take this page away", onclick: () => send({ forget: { id: r.id, place: p.url } }) }, "\u00d7"))),
      button("Forget all of it", async () => await ask("Forget the pages and offers of this job? The next run begins anew.", "Forget") && send({ forget: { id: r.id } }))) : "");
}

const times = (r, edit) => { const box = h("input", { value: r.times.join(", "), "aria-label": "Times", placeholder: "07:00, 13:00, 20:00", onchange: () => edit({ times: box.value }) }); return line("Run times", "The times of the day it runs at, several with a comma between them.", box); };

function phone(d, r, edit) {
  const pick = h("select", { "aria-label": "To my phone", onchange: (e) => edit({ phone_when: e.target.value }) }, d.phones.map(([v, t]) => h("option", { value: v, selected: v === r.phone }, t)));
  const what = { never: "The app sends nothing. The result stands on the page Results and in the chat you chose below.", found: "You get one short message with what it found: name, price, address, and why. Nothing found: no message.", always: "You get a short message after every run, also when nothing was found." }[r.phone];
  return h("div", {}, line("To my phone", what + (d.phone ? "" : " No phone is connected now: Security, Trusted connections."), pick),
    r.asks_phone ? h("div", { class: "note job-twins" }, h("span", { class: "grow" }, "The job's own text also tells the model to write to your phone, and the model decides when. Shall the app do it instead, only when something was found?"), button("Yes, let the app do it", () => edit({ phone_when: "found" }), "primary")) : "");
}

const name = (r, edit) => line("Name", "What the job is called in the lists and in its chat.", h("input", { value: r.named ? r.name : "", placeholder: r.name, "aria-label": "Name", onchange: (e) => edit({ name: e.target.value }) }));

function text(r, edit) {
  const box = h("textarea", { rows: 8, class: "note-box", "aria-label": "The text for the model" }, r.what);
  return h("details", { class: "small" }, h("summary", {}, "The text for the model"), box, r.command ? h("div", { class: "muted" }, `Command: ${r.command}`) : "", r.folder ? h("div", { class: "muted" }, `In ${r.folder}${r.place ? `, its files in ${r.place}` : ""}`) : "", button("Save the text", () => edit({ what: box.value })));
}
