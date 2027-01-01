// Page Jobs, "Results": what every timed job found, in one place, newest first (core/job_results.py). And the line "New results" above the chat list.
import { api, h, $ } from "./api.js";
import { files, heard, items, tick } from "./job_run.js";

let d = null, at = { job: "", found: "" }, go = () => {}, hands = null;
const button = (text, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, text);
const when = (t) => new Date(t * 1000).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
export const forgetResults = () => { d = null; };
/** From a job: only its results. */
export const only = (job) => { at = { job: String(job || ""), found: "" }; d = null; };

/** given: { page(): shows this page, title(chat), open(chat, at) } */
export function start(given) { hands = given; $("resBtn").onclick = () => { only(""); hands.page(); }; count(); setInterval(count, 20000); addEventListener("job-results", count); }
async function count() {
  if (document.hidden) return;
  try { const { fresh, jobs, homes } = await api("/api/results?count=1"); heard(jobs, homes); $("resBtn").classList.toggle("hidden", !fresh); $("resBtn").textContent = `New results (${fresh})`; } catch { /* the app is away */ }
}

export function resultsTab(redraw, tell) {
  if (!d) {
    api(`/api/results?job=${at.job}&found=${at.found}`).then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true));
    return [h("p", { class: "muted small" }, "Loading\u2026")];
  }
  const pick = (key, list, label) => h("select", { "aria-label": label, onchange: (e) => { at[key] = e.target.value; d = null; redraw(); } }, list.map(([v, t]) => h("option", { value: v, selected: at[key] === String(v) }, t)));
  return [h("div", { class: "row act-top" }, pick("job", [["", "All jobs"], ...d.jobs], "Job"), pick("found", [["", "Every run"], ["1", "Only where something was found"]], "Which runs"), d.rows.some(fresh) ? button("All seen", async () => { await tick(d.rows.filter(fresh).map((r) => r.id)); d = null; redraw(); }) : ""),
    ...(d.rows.length ? d.rows.map((r) => one(r, redraw, tell)) : [h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, "Nothing here yet. Each run of a timed job leaves its result here from now on."))]),
    d.more ? h("p", { class: "muted small" }, `And ${d.more} older ones. Choose one job to see more of it.`) : ""];
}

const fresh = (r) => !r.seen && (r.found !== false || r.bad || Boolean(r.files?.length));

function one(r, redraw, tell) {
  const none = r.found === false && !r.bad && !r.files?.length;
  const head = h("div", { class: "row" }, h("span", { class: "grow" }, h("b", { class: r.bad ? "warn-text" : "" }, r.name), h("span", { class: "muted small" }, ` ${when(r.at)}${r.sent ? " \u00b7 sent to your phone" : ""}`), r.seen || none ? "" : h("span", { class: "job-new" }, "new")),
    h("button", { type: "button", class: "link small", onclick: async () => { try { await api("/api/results", { forget: [r.id] }); d = null; redraw(); } catch (e) { tell(e.message, true); } } }, "Remove"));
  if (none) return h("div", { class: "job-none muted small" }, `${r.name}, ${when(r.at)}: nothing found. ${r.short}`);
  return h("div", { class: "perm-card pad job-result" }, head, h("p", {}, r.short),
    items(r), files(r),
    r.text && r.text !== r.short ? h("details", { class: "small" }, h("summary", {}, "All it wrote"), h("pre", {}, r.text)) : "",
    h("div", { class: "row" }, fresh(r) ? button("OK, seen", async () => { await tick([r.id]); d = null; redraw(); }, "primary") : "", button("Open its chat", () => hands.job(r.job, r.name))));
}
