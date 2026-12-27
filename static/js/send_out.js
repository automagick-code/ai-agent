// Permissions, the row "Send out": opened, it shows every kind of sending with an answer of its own, his own lines, and what is never to be said to outside models (core/send_rules.py, leave_check.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { st, steps_, answer, row, settingRow } from "./opts.js";

let d = null, open = false, draft = { name: "", words: "", answer: "ask" };
export function sendRow(act, redraw, tell) {
  const send = async (body) => { try { d = await api("/api/send-rules", body); tell(""); return true; } catch (e) { tell(e.message, true); return false; } };
  const pick = (value, onchange, same = "") => h("select", { class: `answer a-${value || "same"}`, "aria-label": "What counts here", onchange: (e) => onchange(e.target.value) }, [...(same ? [["", same]] : []), ...steps_()].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const box = (key, hint) => h("input", { value: draft[key], placeholder: hint, "aria-label": hint, autocomplete: "off", oninput: (e) => { draft[key] = e.target.value; } });
  const usual = st.data.answers.find((a) => a[0] === act.value)?.[1] || act.value, own = st.data.groups.find((g) => g.id === "send");
  const more = h("details", { class: "sub-rows", open, ontoggle: (e) => { if (e.target.open === open) return; open = e.target.open; if (open && !d) api("/api/send-rules").then((got) => { d = got; redraw(); }).catch((x) => tell(x.message, true)); } }, h("summary", { class: "small" }, "Each kind on its own, and lines of your own"));
  if (d) more.append(...d.kinds.map((k) => row(k.label, k.help, pick(k.answer, (v) => send({ kind: k.id, answer: v }), `as above (${usual})`))),
    ...d.own.map((r) => row(r.name, `Yours. When a command has: ${r.words}`, h("span", { class: "answer-wrap" }, pick(r.answer, (v) => send({ own: { ...r, answer: v } })), h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Remove "${r.name}"?`) && send({ drop: r.id }) }, "Remove")))),
    h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Add your own"), h("div", { class: "muted small" }, "A name, and words that stand in such a command, with commas. Your line wins over \"Send out\", also when it allows more.")),
      h("div", { class: "row wrap" }, box("name", "Name, such as: backup to my NAS"), box("words", "Words, such as: \\\\nas\\backup, rclone copy"), pick(draft.answer, (v) => { draft.answer = v; }), h("button", { type: "button", class: "btn small primary", onclick: async () => { if (await send({ own: draft })) { draft = { name: "", words: "", answer: "ask" }; redraw(); } } }, "Add"))));
  if (own) more.append(...own.items.map(settingRow), h("p", { class: "muted small" }, "Taken out of every text to an outside model without your doing: keys, passwords, e-mail addresses, card numbers and your user name. Whether outside models may be asked at all stands under Chat, Roles."));
  return h("div", { class: "with-sub" }, row(act.label, act.help, answer(act, act.label)), more);
}
export const forgetSend = () => { d = null; };
