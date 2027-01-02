// Page "Other programs": which programs the model may use with mouse and keyboard (core/program_rules.py), and how it moves and types in each (core/manner.py).
import { api, h } from "./api.js";
import { info, st, row, toggle, saveOld } from "./opts.js";
import { manner, said } from "./manner.js";

let d = null, name = "", what = "allow";
const open = new Set();
export const forgetPrograms = () => { d = null; };

const WAYS = [["", "It finds out by itself"], ["command", "Commands"], ["window", "Its window"], ["human", "Natural"]];
/** What it found out about working in this program (core/ways.py); he can say it himself. */
const works = (r, send) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "What works here"), info("Usually a command first, then the buttons of its window, then Natural: it looks at the window and uses mouse and keyboard. What worked after another way had failed comes first the next time."),
  h("div", { class: "muted small" }, !r.way ? "Nothing special found out." : r.way.his ? "You said so. It stays." : `${r.way.why} Found out ${new Date(r.way.at * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}; after a month it is tried anew.`)),
  h("select", { "aria-label": `What works in ${r.name}`, onchange: (e) => send({ name: r.name, way: e.target.value }) }, WAYS.map(([v, t]) => h("option", { value: v, selected: v === (r.way?.way || "") }, t))));

export function programsTab(redraw, tell, settings) {
  const send = async (body) => { try { d = await api("/api/programs", body); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  if (!d) api("/api/programs").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true));
  const usual = st.old.permissions.input === "allow", pick = (value, onchange) => toggle(value ? value === "allow" : usual, (on) => onchange(on ? "allow" : "ask"), "Mouse and keyboard there");
  const box = h("input", { value: name, list: "openPrograms", "aria-label": "Program", placeholder: "Program, such as notepad", autocomplete: "off", oninput: (e) => { name = e.target.value; } });
  const free = (d?.open || []).filter((p) => !d.rules.some((r) => r.name === p));
  const add = async () => { const n = name.trim(); if (!n) return; if (await send({ name: n, ...(what ? { what } : { put: { way: st.data.groups.find((g) => g.id === "input").items.find((x) => x.id === "input.way").value } }) })) { open.add(n.toLowerCase().split(/[\\/]/).pop().replace(/\.exe$/, "")); name = ""; redraw(); } };
  const one = (r) => h("div", { class: "with-sub" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(open.has(r.name)), onclick: () => { if (open.has(r.name)) open.delete(r.name); else open.add(r.name); redraw(); } }, `${open.has(r.name) ? "\u25be" : "\u25b8"} ${d.names[r.name] || r.name}`),
    h("div", { class: "muted small" }, [d.names[r.name] ? r.name : "", said(r.own)].filter(Boolean).join(", "))), pick(r.what, (w) => send({ name: r.name, what: w, ...(w || Object.keys(r.own).length ? {} : { put: { way: "any" } }) }))),
  open.has(r.name) ? h("div", { class: "sub-rows" }, works(r, send), manner(r.own, null, (put) => send({ name: r.name, put }), r.name, true), h("div", { class: "row pad-y" }, h("button", { type: "button", class: "btn small", onclick: () => send({ name: r.name, drop: true }) }, "Take off the list"))) : "");
  return [h("h1", {}, "Mouse and keyboard"),
    h("div", { class: "perm-card" }, row("All other programs", "On: it may use mouse and keyboard in every program. Off: it asks you in the chat, and your yes counts for that one program until the answer is finished.", toggle(usual, (on) => saveOld({ permissions: { input: on ? "allow" : "ask" } }), "Mouse and keyboard in all other programs"))),
    h("h1", {}, "Programs with their own settings"), h("div", { class: "perm-card" }, ...(d?.rules.length ? d.rules.map(one) : [h("div", { class: "muted small pad-y" }, d ? "Empty. Click a program's name here later: how the mouse moves and how it types can be set for each." : "Looking\u2026")]),
      h("div", { class: "row wrap" }, box, h("datalist", { id: "openPrograms" }, (d?.open || []).map((p) => h("option", { value: p }))), pick(what, (w) => { what = w; }), h("button", { type: "button", class: "btn small primary", onclick: add }, "Add")),
      free.length ? h("div", { class: "row wrap small" }, h("span", { class: "muted" }, "Open now:"), free.map((p) => h("button", { type: "button", class: "btn small", title: "Write it into the box", onclick: () => { name = p; redraw(); } }, d.names[p] || p))) : ""),
    ...settings];
}
