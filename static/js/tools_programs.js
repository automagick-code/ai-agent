// Page "Other programs": which programs the model may use with mouse and keyboard, and which never (core/program_rules.py).
import { api, h } from "./api.js";

let d = null, name = "", what = "allow";
export const forgetPrograms = () => { d = null; };
const WHAT = [["allow", "Allow"], ["ask", "Ask"], ["never", "Never"]];

export function programsTab(redraw, tell, settings) {
  const send = async (body) => { try { d = await api("/api/programs", body); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  if (!d) api("/api/programs").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true));
  const pick = (value, onchange, more = []) => h("select", { "aria-label": "What the model may do there", onchange: (e) => onchange(e.target.value) }, [...WHAT, ...more].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const box = h("input", { value: name, "aria-label": "Program", placeholder: "Program, such as notepad", autocomplete: "off", oninput: (e) => { name = e.target.value; } });
  const free = (d?.open || []).filter((p) => !d.rules.some((r) => r.name === p));
  return [h("h1", {}, "Your list of programs"),
    h("p", { class: "muted small" }, "For mouse and keyboard, and for pressing buttons in a program's window. A program that is not here follows \"Mouse and keyboard\" under Permissions. Your browser has its own page. Starting a program with a command is under Permissions too."),
    h("div", { class: "perm-card" }, ...(d?.rules.length ? d.rules.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name)), pick(r.what, (w) => send({ name: r.name, what: w }), [["", "Take off the list"]]))) : [h("div", { class: "muted small pad-y" }, d ? "Empty." : "Looking\u2026")]),
      h("div", { class: "row wrap" }, box, pick(what, (w) => { what = w; }), h("button", { type: "button", class: "btn small primary", onclick: async () => { if (await send({ name, what })) { name = ""; redraw(); } } }, "Add")),
      free.length ? h("div", { class: "row wrap small" }, h("span", { class: "muted" }, "Open now:"), free.map((p) => h("button", { type: "button", class: "btn small", title: "Write it into the box", onclick: () => { name = p; redraw(); } }, p))) : ""),
    ...settings];
}
