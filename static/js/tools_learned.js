// Tools page, tab "Tools": what the app learned from wrong commands (core/learn.py), one line each, and the programs it knows. Look, correct, remove.
import { api, h } from "./api.js";
import { ask, askText } from "./dialog.js";
import { openCard } from "./tools_card.js";
import { info } from "./opts.js";
import { textsOf } from "./tool_texts.js";

const FEW = 30;
let all = false;

export function learnedRows(items, redraw, done, tell) {
  const act = async (x, now) => {
    try { await api("/api/tools/card", { id: x.card, op: "one", part: x.part, at: x.at, was: x.put, now }); await done(); } catch (e) { tell(e.message, true); }
  };
  const one = (x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" },
    h("div", {}, h("b", {}, x.tool), h("span", { class: "muted small" }, `  ${x.kind} · ${x.where}`), x.why ? info(x.why) : ""),
    x.kind === "correction" ? h("div", { class: "small" }, "Wrong: ", h("code", {}, x.find), "  Right: ", h("code", {}, x.put || "(left out)"), x.cwd == null ? "" : `  in ${x.cwd || "the project's folder"}`) : h("div", { class: "small" }, x.put)),
  h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: async () => {
    const now = await askText(x.kind === "correction" ? `What should stand in place of "${x.find}"?` : `The ${x.kind}:`, x.put);
    if (now !== null && now !== x.put) act(x, now);
  } }, "Correct"), h("button", { type: "button", class: "btn small", onclick: async () => await ask("Forget this?") && act(x, null) }, "Remove")));
  if (!items.length) return [h("div", { class: "muted small pad-y" }, "Nothing yet. When a command is wrong and the app finds the form that works, it stands here.")];
  return [...(all ? items : items.slice(0, FEW)).map(one),
    items.length > FEW ? h("button", { type: "button", class: "link", onclick: () => { all = !all; redraw(); } }, all ? "Show fewer" : `Show all ${items.length}`) : ""];
}

export function programList(programs, done, fold) {
  const row = (p) => { const [line, more] = textsOf({ about: p.about || "Its help says nothing about what it is for." }); return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, p.name), h("span", { class: "muted small" }, p.release ? "  " + p.release : ""), more ? info(more) : "", h("div", { class: "muted small" }, line)),
    h("button", { type: "button", class: "btn small", onclick: () => openCard(p.id, done) }, "Card")); };
  return fold("programs", {}, [`Programs it knows (${programs.length})`, info("The first time the model uses a program that the app does not know, the app reads its help text and keeps it here.")], ...programs.map(row));
}
