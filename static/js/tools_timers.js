// Page Jobs, "Timed jobs": what the app does later, or again and again, and belongs to no project (core/timers.py reckons the times and starts it). Those of a project stand in the project: projectTimers.
import { api, h } from "./api.js";
import { info, toggle } from "./opts.js";
import { jobsList } from "./jobs_list.js";
import { only } from "./results.js";
import { show } from "./nav.js";

let list = null;
let form = { url: "", limit: "", watch: "change", command: "", tell: "change", then: "", workflow: "", phone: false, what: "", do: "work", how: "once", date: "", time: "09:00", number: 1, every: "days", weekdays: [] };      // a half-filled form survives a redraw

export const forgetTimers = () => { list = null; };

export function timersTab(redraw, tell) {
  if (!list) {
    api("/api/timers").then((d) => { list = d; redraw(); }).catch((e) => tell(e.message, true));
    return [h("p", { class: "muted small" }, "Loading…")];
  }
  const send = async (body) => {
    try { list = await api("/api/timers", body); tell(""); return true; } catch (e) { tell(e.message, true); return false; }
  };
  const inside = list.rows.filter((r) => r.project_id != null).length;
  return [h("h1", {}, "Your jobs"), ...jobsList(list, send, course, results, tell, (r) => r.project_id == null),
  inside ? h("p", { class: "muted small" }, `${inside} more ${inside === 1 ? "belongs" : "belong"} to a project. ${inside === 1 ? "It stands" : "They stand"} there: Jobs, Projects.`) : "",
  h("h1", {}, "New job"), addBox(redraw, send, list),
  list.rows.some((r) => r.do === "day" || /Daily summary/.test(r.what)) ? "" : h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Daily summary"), h("div", { class: "muted small" }, "Every evening at 21:00: what was done, what went wrong, what waits for you. A job flow you can change.")), h("button", { type: "button", class: "btn small", onclick: () => send({ daily: true }) }, "Add it")))];
}

const results = (page, job) => { only(job); show("Jobs", "Results"); };

/** In a project: its own timed jobs, and a new one that works in its folder. */
const unfolded = new Set();
export function projectTimers(p, tell) {
  const box = h("div", {});
  let d = null, adds = false;
  const send = async (body) => { try { d = await api("/api/timers", body); if (body.add) adds = false; draw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const draw = () => {
    const mine = d.rows.filter((r) => r.project_id === p.id);
    box.replaceChildren(h("details", { class: "perm-card", open: unfolded.has(p.id), ontoggle: (e) => { if (e.target !== e.currentTarget) return; if (e.target.open) unfolded.add(p.id); else unfolded.delete(p.id); } },
      h("summary", {}, `Timed jobs (${mine.length})`, info("What is done later, or again and again, for this project.")), ...jobsList(d, send, course, results, tell, (r) => r.project_id === p.id),
      adds ? addBox(draw, (body) => send({ add: { ...body.add, project: p.id } }), d, p) : h("div", { class: "row pad-y" }, h("button", { type: "button", class: "btn small", onclick: () => { adds = true; draw(); } }, "New job"))));
  };
  api("/api/timers").then((got) => { d = got; draw(); }).catch((e) => tell(e.message, true));
  return box;
}

/** What a watch has seen: the last value, how a number went, and the row of all values behind a click. */
function course(r) {
  const seen = r.seen, last = seen[seen.length - 1], num = (t) => { const m = /\d[\d.,]*/.exec(t.replace(/(\d),(?=\d{3})/g, "$1")); return m ? Number(m[0].replace(",", ".").replace(/\.$/, "")) : NaN; };
  if (!last) return h("div", { class: "muted small" }, r.missed ? `Not seen yet, tried ${r.missed} time${r.missed > 1 ? "s" : ""}.` : "It has not looked yet. \"Do it now\" tries it.");
  const day = (at) => new Date(at * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }), n = seen.map((x) => num(x.value)), low = Math.min(...n), high = Math.max(...n);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  if (n.length > 2 && n.every(Number.isFinite) && high > low) {
    for (const [k, v] of [["viewBox", "0 0 160 32"], ["width", "160"], ["height", "32"], ["role", "img"], ["aria-label", `From ${low} to ${high}`]]) svg.setAttribute(k, v);
    for (const [k, v] of [["fill", "none"], ["stroke", "var(--accent)"], ["stroke-width", "2"], ["points", n.map((v, i) => `${3 + i * 154 / (n.length - 1)},${29 - (v - low) * 26 / (high - low)}`).join(" ")]]) path.setAttribute(k, v);
    svg.append(path);
  }
  return h("details", { class: "small" }, h("summary", {}, h("b", {}, last.value), h("span", { class: "muted" }, ` ${day(last.at)}${r.missed ? `, not seen the last ${r.missed} time${r.missed > 1 ? "s" : ""}` : ""} `), path.parentNode ? svg : ""),
    [...seen].reverse().map((x) => h("div", {}, h("span", { class: "muted" }, `${day(x.at)}  `), x.value, " ", /^https?:/.test(x.url) ? h("a", { href: x.url, target: "_blank", rel: "noreferrer" }, "Open the page") : "")));
}

/** p: the project it is for, none = for no project. Only the flows that count there can be chosen. */
function addBox(redraw, send, list, p = null) {
  const ways = (list.workflows || []).filter((w) => !w.folder || w.folder === p?.folder);
  if (!ways.some((w) => w.path === form.workflow)) form.workflow = "";
  const input = (key, type, more = {}) => h("input", { type, value: form[key], oninput: (e) => { form[key] = e.target.value; }, ...more });
  const choose = (key, options, label) => h("select", { "aria-label": label, onchange: (e) => { form[key] = e.target.value; if (form.do === "watch" && form.how === "once") { form.how = "every"; form.every = "days"; } redraw(); } }, options.map(([v, t]) => h("option", { value: v, selected: v === form[key] }, t)));
  const what = h("textarea", { rows: 2, class: "note-box", "aria-label": "What is to be done", placeholder: form.do === "remind" ? "For example: call the dentist" : form.do === "watch" ? "The thing, exactly. For example: the lowest price of a used RTX 5070 on eBay" : form.do === "check" ? "A name for it (may stay empty)" : form.workflow ? "On what? For example: all new files in C:\\Music\\in" : "For example: look for news about llama.cpp and tell me what matters",
    oninput: (e) => { form.what = e.target.value; } }, form.what);
  const time = form.do === "work" && form.how !== "once" ? input("time", "text", { "aria-label": "Time", placeholder: "07:00, 13:00", style: "width:12em", title: "Several times: a comma between them" }) : input("time", "time", { "aria-label": "Time" }), date = input("date", "date", { "aria-label": "Day" });
  const parts = { once: ["on", date, "at", time],
    days: list.days.map((d) => h("label", { class: "small" }, h("input", { type: "checkbox", checked: form.weekdays.includes(d),
      onchange: (e) => { form.weekdays = e.target.checked ? [...form.weekdays, d] : form.weekdays.filter((x) => x !== d); } }), " " + d.slice(0, 3))).concat(["at", time]),
    every: ["every", input("number", "number", { min: 1, "aria-label": "How many", style: "width:5em" }), choose("every", ["minutes", "hours", "days", "weeks", "months"].map((x) => [x, x]), "Unit"),
      ...(["minutes", "hours"].includes(form.every) ? [] : ["at", time])] }[form.how];
  const add = async () => {
    const clock = form.do === "work" ? { times: form.time } : { time: form.time };
    const body = { what: form.what, do: form.do, ...(form.phone && list.phone ? { phone_when: form.do === "work" ? "found" : "always" } : {}), ...(form.do === "check" ? { command: form.command, tell: form.tell, then: form.then } : {}), ...(form.do === "watch" ? { url: form.url, tell: form.watch, limit: form.limit } : {}), ...(form.do === "work" && form.workflow ? { workflow: form.workflow } : {}), ...(form.how === "once" ? { date: form.date, time: form.time } : form.how === "days" ? { weekdays: form.weekdays, ...clock }
      : { every: form.every, number: form.number, ...(["minutes", "hours"].includes(form.every) ? {} : clock) }) };
    const kept = form.what;
    form.what = "";
    if (!await send({ add: body })) { form.what = kept; redraw(); }
  };
  const flows = form.do === "work" && ways.length
    ? h("div", { class: "row" }, choose("workflow", [["", "No job flow"], ...ways.map((w) => [w.path, `Job flow: ${w.name}`])], "Which job flow")) : "";
  const check = form.do === "check" ? [h("div", { class: "row" }, input("command", "text", { "aria-label": "Command", placeholder: "Command, for example: Get-ChildItem C:\\out", style: "flex:1" })),
    h("div", { class: "row" }, "Tell me", choose("tell", [["change", "when its answer changes"], ["works", "when it starts to work"], ["fails", "when it starts to fail"], ["always", "each time"]], "When it tells you")),
    h("div", { class: "row" }, input("then", "text", { "aria-label": "What the model does then", placeholder: "Then the model should… (may stay empty)", style: "flex:1" }))] : "";
  const watch = form.do === "watch" ? [h("div", { class: "row" }, input("url", "text", { "aria-label": "Address", placeholder: "Its page, if you have one (may stay empty)", style: "flex:1" })),
    h("div", { class: "row" }, "Tell me", choose("watch", list.watch, "When it tells you"), ["below", "above"].includes(form.watch) ? input("limit", "text", { "aria-label": "The number", placeholder: "500", style: "width:7em" }) : ""),
    h("div", { class: "muted small" }, "It only looks. How it looks stands in the job flow \"Watch this for me\", which you can change. The first time it tells you what it sees now, then it keeps quiet until it matters.")] : "";
  return h("div", { class: "perm-card pad form-card" }, what, flows, check, watch, h("div", { class: "row" }, choose("do", [["work", "The model does it"], ["watch", "Watch something for me"], ["check", "Only a command, without the model"], ["remind", "Only remind me"]], "What happens"),
    choose("how", [["once", "Once"], ["days", "On weekdays"], ["every", "Again and again"]], "How often"), ...parts),
  list.phone ? h("label", { class: "row" }, toggle(form.phone, (on) => { form.phone = on; }, "Send the result to my phone"), form.do === "work" ? "To my phone when it finds something (more choices at the job afterwards)" : "Send the result to my phone") : "",
  h("div", { class: "row" }, h("button", { type: "button", class: "btn small primary", onclick: add }, "Add job")));
}
