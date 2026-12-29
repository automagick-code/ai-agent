// Tools page, tab "Tools": what the app learned from wrong commands (core/learn.py), one line each, and the programs it knows. Look, correct, remove.
import { api, h } from "./api.js";
import { ask, askText } from "./dialog.js";
import { openCard } from "./tools_card.js";
import { info, pills } from "./opts.js";
import { textsOf } from "./tool_texts.js";

const FEW = 30, WHERE = { here: "only here", every: "everywhere", off: "not used" };
let all = false;
const day = (t) => new Date(t * 1000).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

export function learnedRows(items, redraw, done, tell) {
  const post = async (body) => { try { await api("/api/tools/card", body); await done(); } catch (e) { tell(e.message, true); } };
  const act = (x, now) => post({ id: x.card, op: "one", part: x.part, at: x.at, was: x.put, now });
  const place = (x) => pills([["off", "Off"], ...(x.home ? [["here", "This project"]] : []), ["every", "Everywhere"]], x.state, (to) => post({ id: x.card, op: "place", at: x.at, was: x.put, to }), `Where it counts: ${x.whole || x.put}`);
  const right = (x) => [x.whole || x.put || "(left out)", ...Object.entries(x.env || {}).map(([k, v]) => `${k}=${v}`)].join("  with ");
  const wrong = (x) => (x.failed?.length ? x.failed : [{ form: x.find }]).map((f) => h("div", {}, "Fails: ", h("code", {}, f.form), f.why ? h("span", { class: "muted" }, "  " + f.why) : ""));
  const count = (x) => (x.last ? `worked ${x.times === 1 ? "once" : x.times + " times"}, last on ${day(x.last)}` : "");
  const one = (x) => h("div", { class: "perm-row learned" }, h("div", { class: "perm-text" },
    h("div", {}, h("b", {}, x.tool), h("span", { class: "muted small" }, "  " + [x.kind === "correction" ? "" : x.kind, x.state === "here" ? "in " + x.where : x.state ? WHERE[x.state] : x.where, count(x)].filter(Boolean).join(" \u00b7 ")), x.why ? info(x.why) : ""),
    x.kind === "correction" ? h("div", { class: "small" }, h("div", {}, "Works: ", h("code", {}, right(x)), x.cwd == null ? "" : `  in ${x.cwd || "the project's folder"}`), ...wrong(x)) : h("div", { class: "small" }, x.put)),
  h("div", { class: "row learned-do" }, x.state ? place(x) : "", h("button", { type: "button", class: "btn small", onclick: async () => {
    const now = await askText(x.kind === "correction" ? `What should stand in place of "${x.find}"?` : `The ${x.kind}:`, x.put);
    if (now !== null && now !== x.put) act(x, now);
  } }, "Correct"), h("button", { type: "button", class: "btn small", onclick: async () => await ask("Forget this?") && act(x, null) }, "Forget")));
  if (!items.length) return [h("div", { class: "muted small pad-y" }, "Nothing yet. When a command fails and another form of it works, both stand here.")];
  return [...(all ? items : items.slice(0, FEW)).map(one),
    items.length > FEW ? h("button", { type: "button", class: "link", onclick: () => { all = !all; redraw(); } }, all ? "Show fewer" : `Show all ${items.length}`) : ""];
}

/** How the tests of a project run, when it has a command of its own for that. */
export const testRows = (rows, drop) => rows.map((t) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("div", {}, h("b", {}, "tests"), h("span", { class: "muted small" }, `  in ${t.name}`)), h("div", { class: "small" }, "Run with: ", h("code", {}, t.command))),
  h("button", { type: "button", class: "btn small", onclick: async () => await ask("Forget this?") && drop({ op: "forget_tests", project: t.project }) }, "Forget")));

/** Tools of the agent that do the same: one click makes one of them, another brings the others back. */
export const twinRows = (twins, joined, send) => [...twins.map((g) => h("div", { class: "perm-row twins" }, h("div", { class: "perm-text" }, h("b", {}, g.tests ? `These ${g.names.length} do the same: they run tests` : `These ${g.names.length} do the same`),
  g.tests ? info("The app runs the tests of a project by itself, so no tool is needed for that.") : "", h("div", { class: "muted small" }, `${g.names.join(", ")}. ${g.keep} would stay, the others can be taken back.`)),
  h("button", { type: "button", class: "btn small", onclick: () => send({ op: "join", ids: g.ids }) }, "Join into one"))),
  ...joined.map((j) => h("div", { class: "perm-row twins" }, h("div", { class: "perm-text" }, h("b", {}, `Joined into ${j.name}`), h("div", { class: "muted small" }, "Put away: " + j.gone.join(", "))), h("button", { type: "button", class: "btn small", onclick: () => send({ op: "apart", id: j.id }) }, "Take back")))];

export function programList(programs, done, fold) {
  const row = (p) => { const [line, more] = textsOf({ about: p.about || "Its help says nothing about what it is for." }); return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, p.name), h("span", { class: "muted small" }, p.release ? "  " + p.release : ""), more ? info(more) : "", h("div", { class: "muted small" }, line)),
    h("button", { type: "button", class: "btn small", onclick: () => openCard(p.id, done) }, "Card")); };
  return fold("programs", {}, [`Programs it knows (${programs.length})`, info("The first time the model uses a program that the app does not know, the app reads its help text and keeps it here.")], ...programs.map(row));
}
