// Learning mode on the page "Your browser": what he showed the model on one website, in his own words, to change or take away (core/site_parts.py).
import { h } from "./api.js";

/** send: brings a change to the app and draws the page anew. */
export function partsOf(r, send) {
  const field = (p, id, label, hint) => h("input", { value: p[id], "aria-label": `${label}: ${p.name}, ${r.name}`, placeholder: hint, autocomplete: "off", onchange: (e) => send({ part: { site: r.name, id: p.id, [id]: e.target.value } }) });
  return [h("div", { class: "perm-row" }, h("div", { class: "perm-text", style: "flex:1" }, h("b", {}, "What is what on this website"),
    h("div", { class: "muted small" }, r.parts.length ? "The model finds these on every page there." : "Nothing yet. Point at a thread, a price or a button and say what it is; the model then finds all that are like it."),
    r.parts.map((p) => h("div", { class: "pad-y" }, h("div", { class: "row", style: "flex-wrap:wrap" }, field(p, "name", "Name", "name"), field(p, "does", "What it does", "what it does"), h("button", { type: "button", class: "btn small", onclick: () => send({ part: { site: r.name, id: p.id, drop: true } }) }, "Remove")),
      h("div", { class: "muted small" }, `${p.by === "model" ? "The model's own guess. " : ""}${p.example ? `For example: ${p.example.slice(0, 90)}` : ""}`)))),
    h("button", { type: "button", class: "btn small", onclick: () => send({ teach: r.name }) }, "Show it what is what"))];
}
