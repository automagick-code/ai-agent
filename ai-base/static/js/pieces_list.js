// Pieces page, left: every piece as a card with a socket (what it needs) and a plug (what it gives), in groups, searchable.
import { h } from "./api.js";
import { S, add, copy, drop, editing, newFlow, newPiece, open, draw } from "./pieces.js";
import { needsOf, fitAt, labelOf } from "./pieces_logic.js";

let find = "", more = "";
export const drag = { what: null };                   // {add: name} or {row: index} while something is dragged

/** kind: needs (a ring) or gives (a filled dot); the color is the type, the words say it too. */
export const plug = (kind, type, extra = "") => h("span", { class: `pz-plug ${kind} t-${type}`, title: S.facts.types[type]?.about || type }, h("i", { "aria-hidden": "true" }), h("span", {}, h("span", { class: "muted" }, kind + " "), (S.facts.types[type]?.short || type) + extra));

export function drawList(box) {
  const top = box.querySelector(".pz-cards")?.scrollTop || 0;
  const search = h("input", { class: "pz-find", type: "search", placeholder: "Search the pieces…", "aria-label": "Search the pieces", "data-k": "find" });
  search.value = find;
  search.oninput = () => { find = search.value; draw(); };
  const words = find.toLowerCase().split(/\s+/).filter(Boolean), types = S.facts.types;
  const hit = (c) => { const text = [c.label, c.name, c.about, types[c.out].short, ...needsOf(c).map(([, s]) => types[s.type].short)].join(" ").toLowerCase(); return words.every((w) => text.includes(w)); };
  const all = Object.values(S.cards).filter(hit);
  const groups = S.facts.groups.map(([id, title]) => {
    const own = all.filter((c) => c.group === id).sort((a, b) => b.own - a.own);
    if (!own.length && (words.length || id !== "flow")) return "";
    return h("section", {}, h("h2", {}, title), own.length ? own.map(one) : h("p", { class: "muted small pz-none" }, "None yet. Put pieces in a row, give it a name and save it: it shows up here."));
  });
  box.replaceChildren(h("div", { class: "pz-make" }, h("button", { type: "button", class: "btn small primary", onclick: newFlow }, "New workflow"),
    h("button", { type: "button", class: "btn small", title: "A piece that runs a tool, with backups when it fails", onclick: () => newPiece("tool") }, "New tool piece"),
    h("button", { type: "button", class: "btn small", title: "One step the model does", onclick: () => newPiece("step") }, "New step piece")),
    search, h("div", { class: "pz-cards", tabindex: "-1" }, all.length ? groups : h("p", { class: "muted small" }, `No piece has "${find}" in it.`)));
  box.querySelector(".pz-cards").scrollTop = top;
}

function one(c) {
  const fit = S.edit ? { ok: true, why: "" } : fitAt(c, S.flow.rows, S.spot, S.cards, S.facts, S.flow.given, editing());
  const seen = more === c.name, needs = needsOf(c);
  const card = h("div", { class: "pz-card" + (fit.ok ? "" : " dim") + (c.own ? " own" : ""), draggable: S.edit || fit.never ? null : "true",
    ondragstart: (e) => { drag.what = { add: c.name }; e.dataTransfer.setData("text/plain", c.label); e.dataTransfer.effectAllowed = "copy"; document.body.classList.add("pz-dragging"); },
    ondragend: () => { drag.what = null; document.body.classList.remove("pz-dragging"); } },
  h("div", { class: "pz-card-top" },
    h("button", { type: "button", class: "pz-add", "data-k": "add:" + c.name, "aria-label": `Add ${c.label}`, "aria-disabled": fit.never ? "true" : null,
      title: S.edit ? "Close the open piece first" : fit.ok ? "Add it to the workflow" : fit.never ? fit.why : "Add it anyway: the app offers what is missing",
      onclick: () => add(c.name) }, h("b", {}, c.label), h("span", { class: "muted small clamp" }, c.about)),
    h("button", { type: "button", class: "pz-more", "data-k": "more:" + c.name, "aria-expanded": String(seen), title: "More about this piece", "aria-label": `More about ${c.label}`, onclick: () => { more = seen ? "" : c.name; draw(); } }, seen ? "▴" : "▾")),
  h("div", { class: "pz-plugs" }, needs.map(([, s]) => plug("needs", s.type, s.optional ? " (if there)" : "")), plug("gives", c.out)),
  fit.ok ? "" : h("div", { class: "pz-why small" }, fit.why), seen ? details(c, needs) : "");
  return card;
}

function details(c, needs) {
  const flow = "chain" in c.do, job = "job" in c.do, btn = (text, run, title = "") => h("button", { type: "button", class: "btn small", title, onclick: run }, text);
  return h("div", { class: "pz-details small" }, h("p", {}, c.about),
    needs.length ? h("div", {}, h("b", {}, "Needs: "), needs.map(([, s]) => `${S.facts.types[s.type].short}, ${s.about || ""}${s.optional ? " (only if there)" : ""}`).join("; ")) : "",
    h("div", {}, h("b", {}, "Gives: "), S.facts.types[c.out].about),
    flow ? h("div", {}, h("b", {}, "Inside: "), c.do.chain.map((r) => labelOf(r.use)).join(" → ")) : "",
    c.used_by.length ? h("div", {}, h("b", {}, "Used by: "), c.used_by.map(labelOf).join(", ")) : "",
    h("div", { class: "muted" }, c.own ? `Yours, version ${c.version}` + (c.saved ? `, saved ${c.saved}` : "") + (c.replaces ? ". It takes the place of the one that came with the app." : "") : "Came with the app"),
    h("div", { class: "row" }, c.own ? btn(flow ? "Open" : "Change", () => open(c.name)) : "",
      job ? "" : flow || !c.own ? (flow ? "" : btn("Copy to change it", () => copy(c.name), "Your own copy; this one stays as it is")) : btn("Copy", () => copy(c.name)),
      c.own ? btn("Take out", () => drop(c.name)) : ""));
}
