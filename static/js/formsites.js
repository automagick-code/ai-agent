// Page "Forms": what is filled in and remembered, and on which websites (core/my_details.py).
import { api, h } from "./api.js";
import { ask, askText } from "./dialog.js";

let d = null, name = "", open = "";
const FROM = { model: "the model filled in", typed: "you typed yourself", browser: "is in your browser's list" };
export const forgetForms = () => { d = null; };
export function formsTab(redraw, tell, settings) {
  const send = async (body) => { try { d = await api("/api/browser", body); if (d.said) tell(d.said); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
  if (!d) { api("/api/browser").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [...settings, h("p", { class: "muted small" }, "Loading\u2026")]; }
  const pick = (value, onchange) => h("select", { "aria-label": "What counts there", onchange: (e) => onchange(e.target.value) }, [["yes", "Fill in and remember"], ["never", "Never"], ["", "Ask me again"]].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const told = (f) => { const n = Object.values(f.fields); return [f.from.length ? `Only what ${f.from.map((s) => FROM[s]).join(" or ")}` : "", n.length ? `${n.filter((v) => v !== "no").length} chosen by you, ${n.filter((v) => v === "no").length} left out` : ""].filter(Boolean).join(". ") || "Everything it remembers; it asks where there are several"; };
  const only = (f) => {
    const put = (from, fields) => send({ limit: { name: f.name, from, fields } }), all = Object.keys(FROM), from = f.from.length ? f.from : all;
    const field = ([id, label]) => {
      const known = [...new Set(d.known.filter((k) => k.what === id).map((k) => k.value))], now = f.fields[id] || "", own = now && now !== "no" && !known.includes(now) ? [now] : [];
      return h("div", { class: "mem-row small" }, h("span", {}, label), h("select", { "aria-label": `${label} on ${f.name}`, onchange: async (e) => { const v = e.target.value === "+" ? await askText(`${label} for ${f.name}`) : e.target.value; if (v == null) return redraw(); put(f.from, { ...f.fields, [id]: v }); } },
        [["", known.length > 1 ? "what it remembers, ask me which" : known.length ? "what it remembers" : "nothing known yet"], ["no", "Leave empty"], ...[...known, ...own].map((v) => [v, v]), ["+", "Something else\u2026"]].map(([v, t]) => h("option", { value: v, selected: v === now }, t))));
    };
    return h("div", { class: "sub-rows" }, h("div", { class: "row wrap small" }, h("b", {}, "It may use"), all.map((s) => h("label", {}, h("input", { type: "checkbox", checked: from.includes(s), onchange: (e) => { const now = e.target.checked ? [...from, s] : from.filter((x) => x !== s); if (!now.length) { tell("At least one, or set the website to Never.", true); return redraw(); } put(now, f.fields); } }), ` what ${FROM[s]}`))), d.kinds.map(field));
  };
  return [...settings,
    d.waiting.length ? h("h1", {}, "Waiting for your word") : "", ...d.waiting.map((w) => h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, w.site), h("div", { class: "muted small" }, `Typed there: ${w.what.join(", ")}. Kept only until you decide or close the app.`)),
      h("span", { class: "answer-wrap" }, button("Remember for this website", () => send({ form: { name: w.site, what: "yes" } }), "primary"), button("Never there", () => send({ form: { name: w.site, what: "never" } })))))),
    h("h1", {}, "Websites"), h("div", { class: "perm-card" }, d.forms.length ? d.forms.map((f) => [h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, f.name), h("div", { class: "muted small" }, f.what === "never" ? "" : told(f))), h("span", { class: "answer-wrap" }, f.what === "yes" ? button(open === f.name ? "Close" : "What it gets", () => { open = open === f.name ? "" : f.name; redraw(); }) : "", pick(f.what, (what) => send({ form: { name: f.name, what } })))), open === f.name && f.what === "yes" ? only(f) : ""]).flat() : h("div", { class: "muted small pad-y" }, "None yet. You are asked the first time."),
      h("div", { class: "row wrap" }, h("input", { value: name, placeholder: "example.com", "aria-label": "Website", oninput: (e) => { name = e.target.value; } }), button("Add", async () => { if (await send({ form: { name, what: "yes" } })) { name = ""; redraw(); } }))),
    h("div", { class: "page-head tools-head" }, h("h1", {}, "What it remembers"), d.known.length ? h("button", { type: "button", class: "link", onclick: async () => await ask("Forget everything that is kept for forms?") && send({ forget: "all" }) }, "Forget all") : ""),
    h("div", { class: "perm-card" }, d.known.length ? d.known.map((k) => h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, k.label + ": "), k.value, k.sites.length ? h("span", { class: "muted" }, "  " + k.sites.slice(-3).join(", ")) : ""),
      h("button", { type: "button", class: "link", title: "Forget this one", "aria-label": `Forget ${k.value}`, onclick: () => send({ forget: { what: k.what, value: k.value } }) }, "\u2715"))) : h("div", { class: "muted small pad-y" }, "Nothing yet.")),
    d.list ? h("div", { class: "row" }, h("span", { class: "muted small" }, "The browser's own list: " + d.list), button("Look again now", () => send({ look: true }))) : ""];
}
