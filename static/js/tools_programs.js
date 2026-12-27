// Page "Other programs": which programs the model may use with mouse and keyboard, and which never (core/program_rules.py).
import { api, h } from "./api.js";
import { head, st, row, pills, saveOld } from "./opts.js";

let d = null, name = "", what = "allow", slow = "";
export const forgetPrograms = () => { d = null; };
const WHAT = [["never", "Never"], ["ask", "Ask"], ["allow", "Allow"]];

export function programsTab(redraw, tell, settings) {
  const send = async (body) => { try { d = await api("/api/programs", body); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  if (!d) api("/api/programs").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true));
  const pick = (value, onchange, more = []) => h("select", { "aria-label": "What the model may do there", onchange: (e) => onchange(e.target.value) }, [...WHAT, ...more].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const box = h("input", { value: name, "aria-label": "Program", placeholder: "Program, such as notepad", autocomplete: "off", oninput: (e) => { name = e.target.value; } });
  const slowBox = h("input", { value: slow, list: "openPrograms", "aria-label": "Program for letter by letter", placeholder: "Program, such as putty", autocomplete: "off", oninput: (e) => { slow = e.target.value; } });
  const free = (d?.open || []).filter((p) => !d.rules.some((r) => r.name === p));
  return [h("h1", {}, "Mouse and keyboard"),
    h("div", { class: "perm-card" }, row("Programs that are not in the list", "Ask: one question in the chat, your yes counts for that whole answer. Off: it uses no window at all, also none from the list.", pills([["off", "Off"], ["ask", "Ask"], ["allow", "Allow"]], st.old.permissions.input, (v) => saveOld({ permissions: { input: v } })))), h("h1", {}, "Programs with their own answer"), h("div", { class: "perm-card" }, ...(d?.rules.length ? d.rules.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, d.names[r.name] || r.name), d.names[r.name] ? h("span", { class: "muted small" }, `  ${r.name}`) : ""), pick(r.what, (w) => send({ name: r.name, what: w }), [["", "Take off the list"]]))) : [h("div", { class: "muted small pad-y" }, d ? "Empty." : "Looking\u2026")]),
      h("div", { class: "row wrap" }, box, pick(what, (w) => { what = w; }), h("button", { type: "button", class: "btn small primary", onclick: async () => { if (await send({ name, what })) { name = ""; redraw(); } } }, "Add")),
      free.length ? h("div", { class: "row wrap small" }, h("span", { class: "muted" }, "Open now:"), free.map((p) => h("button", { type: "button", class: "btn small", title: "Write it into the box", onclick: () => { name = p; redraw(); } }, d.names[p] || p))) : ""),
    head("Letter by letter", "", "Programs in which pasting does not work. The model types there one letter after the other, always. In a job flow or in the chat you can also just say it for one time: \"type my clipboard into X, letter by letter, 10 letters a second, like a person, Shift+Enter for new lines\"."),
    h("div", { class: "perm-card" }, d?.letters.length ? d.letters.map((p) => row(d.names[p] || p, "", h("button", { type: "button", class: "btn small", onclick: () => send({ name: p, letters: false }) }, "Take off the list"))) : "",
      h("div", { class: "row wrap" }, slowBox, h("datalist", { id: "openPrograms" }, (d?.open || []).map((p) => h("option", { value: p }))), h("button", { type: "button", class: "btn small primary", onclick: async () => { if (await send({ name: slow, letters: true })) { slow = ""; redraw(); } } }, "Add"))),
    ...settings];
}
