// Permissions, one row of "One by one", opened: its parts, each with an answer of its own, and his own lines, for good, until a day, or so many times (core/act_rules.py). "Send out" has a file of its own: send_out.js.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { steps_, answer, row, st, info } from "./opts.js";

let d = null, asked = false;
const open = new Set(), drafts = {};
const EMPTY = () => ({ name: "", words: "", answer: "yes", left: "", until: "" });
export const forgetActs = () => { d = null; asked = false; };

const pick = (value, onchange, same = "") => h("select", { class: `answer a-${value || "same"}`, "aria-label": "What counts here", onchange: (e) => onchange(e.target.value) }, [...(same ? [["", same]] : []), ...steps_()].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));

/** The row with its name to click; body() is drawn below it while it is open. Also for "Send out". */
export function fold(act, on, set, turn, body) {
  const about = [act.help.length > 64 ? "" : act.help, set ? `${set} set apart` : ""].filter(Boolean).join(" \u00b7 ");
  return h("div", { class: "with-sub" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(on), onclick: turn }, `${on ? "\u25be" : "\u25b8"} ${act.label}`), act.help.length > 64 ? info(act.help) : "", about ? h("div", { class: "muted small" }, about) : ""), answer(act, act.label)), on ? body() : "");
}

export function actRow(act, redraw, tell) {
  const id = act.id.slice(3), draft = drafts[id] ||= EMPTY();
  if (!d && !asked) { asked = true; api("/api/act-rules").then((got) => { d = got; redraw(); }).catch((x) => tell(x.message, true)); }
  const send = async (body) => { try { d = await api("/api/act-rules", body); tell(""); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const usual = st.data.answers.find((a) => a[0] === act.value)?.[1] || act.value, parts = d?.parts[id] || [], own = (d?.own || []).filter((r) => r.act === id), set = parts.filter((p) => p.answer).length + own.length;
  const box = (key, hint, more = {}) => h("input", { value: draft[key], placeholder: hint, "aria-label": hint, autocomplete: "off", oninput: (e) => { draft[key] = e.target.value; }, ...more });
  const till = (r) => [r.left != null ? (r.left ? `${r.left} time${r.left > 1 ? "s" : ""} left` : "used up") : "", r.until ? `until ${r.until}` : ""].filter(Boolean).join(", ");
  const more = () => h("div", { class: "sub-rows" },
    parts.map((p) => row(p.label, p.help, pick(p.answer, (v) => send({ part: p.id, answer: v }), `as above (${usual})`))),
    own.map((r) => row(r.name, `Yours. When a command has: ${r.words}${till(r) ? `. ${till(r)}` : ""}`, h("span", { class: "answer-wrap" }, r.over ? h("span", { class: "muted small" }, "does not count any more") : "", pick(r.answer, (v) => send({ own: { ...r, answer: v } })), h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Remove "${r.name}"?`) && send({ drop: r.id }) }, "Remove")))),
    h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Add your own"), h("div", { class: "muted small" }, "Words that stand in such a command, with commas. Your line counts instead of the row above, also when it allows more. \"How often\" 1 = one time only.")),
      h("div", { class: "row wrap" }, box("words", "Words, such as: winget install VideoLAN.VLC", { style: "flex:1 1 220px" }), box("name", "Name (may stay empty)"), pick(draft.answer, (v) => { draft.answer = v; }), box("left", "How often", { type: "number", min: 1, title: "Empty = as often as it likes" }), h("label", { class: "small" }, "until ", box("until", "Until this day", { type: "date" })),
        h("button", { type: "button", class: "btn small primary", onclick: async () => { if (await send({ own: { ...draft, act: id } })) { drafts[id] = EMPTY(); redraw(); } } }, "Add"))));
  return fold(act, open.has(id), set, () => { if (open.has(id)) open.delete(id); else open.add(id); redraw(); }, more);
}
