// Tools page, tab "Timers": what the app does later, or again and again (core/timers.py reckons the times and starts it).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { toggle } from "./opts.js";

let list = null;
let form = { command: "", tell: "change", then: "", workflow: "", phone: false, what: "", do: "work", how: "once", date: "", time: "09:00", number: 1, every: "days", weekdays: [] };      // a half-filled form survives a redraw

export const forgetTimers = () => { list = null; };

export function timersTab(redraw, tell) {
  if (!list) {
    api("/api/timers").then((d) => { list = d; redraw(); }).catch((e) => tell(e.message, true));
    return [h("p", { class: "muted small" }, "Loading…")];
  }
  const send = async (body) => {
    try { list = await api("/api/timers", body); tell(""); return true; } catch (e) { tell(e.message, true); return false; }
  };
  const link = (text, onclick) => h("button", { type: "button", class: "link", onclick }, text);
  const when = (r) => (r.on ? "next: " + new Date(r.next * 1000).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "switched off");
  const one = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.what),
    h("div", { class: "muted small" }, `${{ remind: "Reminder", day: "The summary of the day", check: `Check without the model, tells you ${r.tell}` }[r.do] || "The model does it"} · ${r.says} · ${when(r)}${r.ran ? ` · ran ${r.ran} times` : ""}${r.folder ? ` · in ${r.folder}` : ""}${r.phone ? " · the result goes to your phone" : ""}`), r.command ? h("div", { class: "small" }, h("code", {}, r.command), r.then ? ` Then the model: ${r.then}` : "") : ""),
  h("div", { class: "row" }, list.phone || r.phone ? link(r.phone ? "Not to my phone" : "To my phone", () => send({ phone: { id: r.id, on: !r.phone } })) : "", link(r.on ? "Switch off" : "Switch on", () => send({ switch: { id: r.id, on: !r.on } })), link("Do it now", () => send({ now: r.id })),
    link("Delete", async () => await ask("Delete this timer?") && send({ remove: r.id }))));
  return [h("h1", {}, "Your timers"),
  h("div", { class: "perm-card" }, list.rows.length ? list.rows.map(one) : h("div", { class: "muted small pad-y" }, "None yet.")),
  h("h1", {}, "New timer"), addBox(redraw, send),
  list.rows.some((r) => r.do === "day" || /Daily summary/.test(r.what)) ? "" : h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Daily summary"), h("div", { class: "muted small" }, "Every evening at 21:00: what was done, what went wrong, what waits for you. A job flow you can change.")), h("button", { type: "button", class: "btn small", onclick: () => send({ daily: true }) }, "Add it")))];
}

function addBox(redraw, send) {
  const input = (key, type, more = {}) => h("input", { type, value: form[key], oninput: (e) => { form[key] = e.target.value; }, ...more });
  const choose = (key, options, label) => h("select", { "aria-label": label, onchange: (e) => { form[key] = e.target.value; redraw(); } }, options.map(([v, t]) => h("option", { value: v, selected: v === form[key] }, t)));
  const what = h("textarea", { rows: 2, class: "note-box", "aria-label": "What is to be done", placeholder: form.do === "remind" ? "For example: call the dentist" : form.do === "check" ? "A name for it (may stay empty)" : form.workflow ? "On what? For example: all new files in C:\\Music\\in" : "For example: look for news about llama.cpp and tell me what matters",
    oninput: (e) => { form.what = e.target.value; } }, form.what);
  const time = input("time", "time", { "aria-label": "Time" }), date = input("date", "date", { "aria-label": "Day" });
  const parts = { once: ["on", date, "at", time],
    days: list.days.map((d) => h("label", { class: "small" }, h("input", { type: "checkbox", checked: form.weekdays.includes(d),
      onchange: (e) => { form.weekdays = e.target.checked ? [...form.weekdays, d] : form.weekdays.filter((x) => x !== d); } }), " " + d.slice(0, 3))).concat(["at", time]),
    every: ["every", input("number", "number", { min: 1, "aria-label": "How many", style: "width:5em" }), choose("every", ["minutes", "hours", "days", "weeks", "months"].map((x) => [x, x]), "Unit"),
      ...(["minutes", "hours"].includes(form.every) ? [] : ["at", time])] }[form.how];
  const add = async () => {
    const body = { what: form.what, do: form.do, ...(form.phone && list.phone ? { phone: true } : {}), ...(form.do === "check" ? { command: form.command, tell: form.tell, then: form.then } : {}), ...(form.do === "work" && form.workflow ? { workflow: form.workflow } : {}), ...(form.how === "once" ? { date: form.date, time: form.time } : form.how === "days" ? { weekdays: form.weekdays, time: form.time }
      : { every: form.every, number: form.number, ...(["minutes", "hours"].includes(form.every) ? {} : { time: form.time }) }) };
    const kept = form.what;
    form.what = "";
    if (!await send({ add: body })) { form.what = kept; redraw(); }
  };
  const flows = form.do === "work" && list.workflows?.length
    ? h("div", { class: "row" }, choose("workflow", [["", "No workflow"], ...list.workflows.map((w) => [w.path, `Workflow: ${w.name} (${w.project})`])], "Which workflow")) : "";
  const check = form.do === "check" ? [h("div", { class: "row" }, input("command", "text", { "aria-label": "Command", placeholder: "Command, for example: Get-ChildItem C:\\out", style: "flex:1" })),
    h("div", { class: "row" }, "Tell me", choose("tell", [["change", "when its answer changes"], ["works", "when it starts to work"], ["fails", "when it starts to fail"], ["always", "each time"]], "When it tells you")),
    h("div", { class: "row" }, input("then", "text", { "aria-label": "What the model does then", placeholder: "Then the model should… (may stay empty)", style: "flex:1" }))] : "";
  return h("div", { class: "perm-card pad form-card" }, what, flows, check, h("div", { class: "row" }, choose("do", [["work", "The model does it"], ["check", "Only a command, without the model"], ["remind", "Only remind me"]], "What happens"),
    choose("how", [["once", "Once"], ["days", "On weekdays"], ["every", "Again and again"]], "How often"), ...parts),
  list.phone ? h("label", { class: "row" }, toggle(form.phone, (on) => { form.phone = on; }, "Send the result to my phone"), "Send the result to my phone") : "",
  h("div", { class: "row" }, h("button", { type: "button", class: "btn small primary", onclick: add }, "Add timer")));
}
