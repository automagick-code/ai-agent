// "Stop here until ...": what a red step waits for (core/waits.py, web/api_waits.py).
import { api, h } from "./api.js";

const form = { kind: "step", of: "", file: "", command: "", date: "", time: "" };
let jobs = null;

/** The little form under a step. done(plan) after it was set, again() draws it anew. */
export function untilForm(chat, i, { done, again, stop, fail }) {
  if (!jobs) { api("/api/waits").then((d) => { jobs = d.jobs; again(); }).catch((e) => fail(e.message)); return h("div", { class: "plan-quiet" }, "Loading…"); }
  const text = (key, more) => h("input", { type: "text", value: form[key], oninput: (e) => { form[key] = e.target.value; }, ...more });
  const kinds = [["step", "a step or job is done"], ["file", "a file is there"], ["command", "a command works"], ["time", "a time"]];
  const select = (value, options, label, onchange) => h("select", { "aria-label": label, onchange: (e) => onchange(e.target.value) }, options.map(([v, t]) => h("option", { value: v, selected: v === value }, t)));
  const field = {
    step: () => {
      const rows = jobs.flatMap((j) => [...(j.chat === chat ? [] : [[JSON.stringify([j.chat, null]), `${j.project || j.what}: the whole job`]]),
        ...j.steps.filter((s) => !(j.chat === chat && s.id === i.id)).map((s) => [JSON.stringify([j.chat, s.id]), `${j.chat === chat ? "here" : j.project || j.what.slice(0, 30)}: ${s.number} ${s.short}`])]);
      if (!rows.some(([v]) => v === form.of)) form.of = rows[0]?.[0] || "";
      return rows.length ? select(form.of, rows, "Which step", (v) => { form.of = v; }) : h("div", { class: "plan-quiet" }, "There is no other open step.");
    },
    file: () => text("file", { "aria-label": "File", placeholder: "C:\\Files\\out\\*.txt" }),
    command: () => [text("command", { "aria-label": "Command", placeholder: "Test-Path C:\\out\\done.txt" }), h("div", { class: "plan-quiet" }, "Tried once a minute, without asking you again.")],
    time: () => h("div", { class: "row" }, text("date", { type: "date", "aria-label": "Day" }), text("time", { type: "time", "aria-label": "Time" })),
  }[form.kind]();
  const set = async () => {
    const [of, step] = form.kind === "step" && form.of ? JSON.parse(form.of) : ["", null];
    try { const got = await api("/api/waits", { chat, item: i.id, kind: form.kind, of, step, file: form.file, command: form.command, date: form.date, time: form.time }); jobs = null; done(got.plan); } catch (e) { fail(e.message); }
  };
  return h("div", { class: "plan-until" }, h("span", { class: "plan-label" }, "Stop here until"), select(form.kind, kinds, "What it waits for", (v) => { form.kind = v; again(); }), field,
    h("div", { class: "plan-buttons" }, h("button", { type: "button", class: "btn small primary", onclick: set }, "Set"), h("button", { type: "button", class: "btn small", onclick: () => { jobs = null; stop(); } }, "Cancel")));
}
