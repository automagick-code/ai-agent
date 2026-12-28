// The Helper on the page Roles: a line for each way of getting stuck, each with its own text, job flow and what is done with the answer; lines of his own come first (core/role_cards.py CASES, core/outside_text.py).
import { h } from "./api.js";
import { forgetFlowUse, needFlows } from "./flow_pick.js";
import { head, row } from "./opts.js";
import { area, button } from "./role_text.js";

const typed = {}, unfolded = new Set();                 // typed: "case:field" -> text not kept yet
let fresh = "";                                         // a line of his own he is writing

export const flowPicker = (value, put, redraw, none = "Choose a job flow") => { const names = needFlows(redraw)?.names || []; return h("select", { "aria-label": "Job flow", onchange: (e) => put(e.target.value) }, h("option", { value: "" }, names.length ? none : "Make one first: Jobs, Job flows"), names.map((n) => h("option", { value: n, selected: n === value }, n))); };
export const contactPicker = (contacts, value, put, none) => h("select", { "aria-label": "Who is asked", onchange: (e) => put(e.target.value) }, h("option", { value: "" }, none), contacts.map((c) => h("option", { value: c.id, selected: c.id === value }, c.name)));

/** below: whom it asks and what may leave this PC (outside.js). */
export function helperPage({ d, contacts, send, tell, draw, below }) {
  const what = (c, usual, put) => h("span", { class: "answer-wrap" }, h("select", { "aria-label": "What is done", onchange: (e) => put({ do: e.target.value }) }, [["outside", "Ask outside"], ["flow", "Follow a job flow"], ["usual", usual]].map(([v, t]) => h("option", { value: v, selected: v === c.do }, t))),
    c.do === "outside" ? contactPicker(contacts, c.who, (who) => put({ who }), "the ones below") : c.do === "flow" ? flowPicker(c.flow, (flow) => put({ flow }), draw) : "");
  const text = (key, field, title, help, usual, c, put, rows) => {
    const at = `${key}:${field}`, now = typed[at] ?? (c[field] || usual), keep = async (v, said) => { if (await put({ [field]: v.trim() === usual.trim() ? "" : v })) { delete typed[at]; tell(said); } };
    return h("div", { class: "pad-y" }, h("div", {}, h("b", { class: "small" }, title), h("span", { class: "muted small" }, c[field] ? "  changed by you" : "  the usual")), help ? h("div", { class: "muted small" }, help) : "", area(now, rows, title, (v) => { typed[at] = v; }),
      h("div", { class: "row" }, button("Keep", () => keep(typed[at] ?? now, "Kept."), "primary"), c[field] || typed[at] != null ? button("Restore the original", () => keep("", "The original is back.")) : ""));
  };
  /** The text of a case, folded under its line. id: of the app's case, or the number of his own. */
  const more = (id, c, put) => {
    const key = String(id), make = button("Make a job flow for this", async () => { const got = await send({ op: "help_flow", case: id }); if (got) { forgetFlowUse(); tell(`The job flow "${got.made}" is made and chosen here. Change it under Jobs, Job flows.`); } });
    return h("details", { class: "case-more", open: unfolded.has(key), ontoggle: (e) => { if (e.target.open) unfolded.add(key); else unfolded.delete(key); } }, h("summary", { class: "small" }, "Its text and job flow", h("span", { class: "muted" }, c.ask || c.then ? "  changed by you" : "")),
      c.do === "outside" ? [text(key, "ask", "What is sent outside", "The app fills in: <step>, <done> (when it is done), <happened>, <tried>, <code>, <advice> (earlier answers). You still see the filled text before it goes.", d.ask_usual, c, put, 12),
        text(key, "then", "What your model does with the answer", "The app always adds that the answer is a stranger's advice, not your word.", d.then_usual, c, put, 3), row("Job flow beside it", "Followed together with the answer.", h("span", { class: "answer-wrap" }, flowPicker(c.also, (also) => put({ also }), draw, "none"), make))]
        : c.do === "flow" ? [text(key, "then", "Said together with the flow", "May stay empty.", "", c, put, 3), h("div", { class: "row" }, make)] : [h("div", { class: "muted small pad-y" }, "The app does this by itself, there is no text to change."), h("div", { class: "row" }, make)]);
  };
  const rows = d.help_own, set = (n) => (change) => send({ op: "help_own", rows: rows.map((r, k) => (k === n ? { ...r, ...change } : r)) }), put = (id) => (change) => send({ op: "help", case: id, put: change });
  const drop = (n) => { unfolded.clear(); for (const k of Object.keys(typed)) if (/^\d/.test(k)) delete typed[k]; send({ op: "help_own", rows: rows.filter((_, k) => k !== n) }); };
  const box = h("input", { value: fresh, placeholder: "web_search, or: access denied", "aria-label": "When this stands in it", style: "min-width:220px", oninput: (e) => { fresh = e.target.value; } });
  const add = async () => { if (fresh.trim() && await send({ op: "help_own", rows: [...rows, { when: fresh.trim(), do: "outside" }] })) { fresh = ""; draw(); } };
  return [head("What is done when it is stuck", "", "Can somebody outside not be asked (nobody chosen, or it may not leave this PC), the app does what the last choice says."), h("div", { class: "perm-card" }, d.cases.flatMap((c) => [row(c.title, c.about, what(d.help[c.id], c.usual, put(c.id))), more(c.id, d.help[c.id], put(c.id))]),
      row("You say \"ask NAME\"", "That contact is asked, whatever stands here.", ""), row("A tool may fail", "So often in a row, then it counts as stuck.", h("span", { class: "answer-wrap" }, h("input", { type: "number", min: d.tries_from, max: d.tries_to, value: d.tries, "aria-label": "Tries", onchange: (e) => send({ op: "tries", value: Number(e.target.value) }) }), h("span", { class: "muted small" }, "times")))),
    head("Your own cases", "", "They count before the ones above. Write the name of a tool, or words out of an error; one of them is enough."), h("div", { class: "perm-card" }, rows.flatMap((c, n) => [h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("span", { class: "muted small" }, "When this stands in it: "), h("b", {}, c.when)), what(c, "What the app does without help", set(n)), button("Remove", () => drop(n))), more(n, c, set(n))]),
      h("div", { class: "row pad-y" }, box, button("Add", add))), below];
}
