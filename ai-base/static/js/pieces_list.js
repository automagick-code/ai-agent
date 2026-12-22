// Pieces page, left: a few big pieces, then the user's own; "All pieces" shows the rest in groups, searchable. What a piece needs and gives is behind ▾.
import { h } from "./api.js";
import { S, add, copy, drop, editing, newPiece, open, draw } from "./pieces.js";
import { BIG, ICONS, iconOf } from "./pieces_big.js";
import { BOXES, needsOf, fitAt, labelOf } from "./pieces_logic.js";

let find = "", more = "";
export const drag = { what: null };                   // {add: name} or {row: path} while something is dragged

/** kind: needs (a ring) or gives (a filled dot); the color is the type, the words say it too. */
export const plug = (kind, type, extra = "") => h("span", { class: `pz-plug ${kind} t-${type}`, title: S.facts.types[type]?.about || type }, h("i", { "aria-hidden": "true" }), h("span", {}, h("span", { class: "muted" }, kind + " "), (S.facts.types[type]?.short || type) + extra));

const inner = (c) => S.facts.inner.includes(c.name);
/** The user's own: saved pieces and workflows, and the commands and scripts the agent saved. */
const yours = (c) => c.own || (c.by === "tool" && c.do.tool?.[0]?.tool === "tool");

export function drawList(box) {
  const top = box.querySelector(".pz-cards")?.scrollTop || 0;
  const mine = Object.values(S.cards).filter((c) => yours(c) && !inner(c)).sort((a, b) => ("chain" in b.do) - ("chain" in a.do));
  const kids = S.allPieces ? every(mine) : [h("h2", {}, S.flow.rows.length ? "Click what comes next" : "Or click what it should do"), BIG.map(big),
    mine.length ? [h("h2", {}, "Yours"), mine.map(one)] : "",
    h("button", { type: "button", class: "btn pz-all", "data-k": "all", onclick: () => { S.allPieces = true; draw(); document.querySelector(".pz-cards").scrollTop = 0; } }, "All pieces…")];
  box.replaceChildren(h("div", { class: "pz-cards", tabindex: "-1" }, ...kids.flat(Infinity).filter(Boolean)));
  box.querySelector(".pz-cards").scrollTop = top;
}

function every(mine) {
  const search = h("input", { class: "pz-find", type: "search", placeholder: "Search…", "aria-label": "Search the pieces", "data-k": "find" });
  search.value = find;
  search.oninput = () => { find = search.value; draw(); };
  const words = find.toLowerCase().split(/\s+/).filter(Boolean), hit = (text) => words.every((w) => text.toLowerCase().includes(w));
  const all = Object.values(S.cards).filter((c) => !inner(c) && !mine.includes(c) && hit(`${c.label} ${c.name} ${c.about}`)), own = mine.filter((c) => hit(`${c.label} ${c.name} ${c.about}`));
  const boxes = Object.entries(BOXES).filter(([, b]) => hit(`${b.label} ${b.about} box loop`));
  const groups = S.facts.groups.map(([id, title]) => { const rows = all.filter((c) => c.group === id); return rows.length ? [h("h2", {}, id === "flow" ? "Ready-made" : title), rows.map(one)] : ""; });
  return [h("button", { type: "button", class: "btn pz-all", "data-k": "few", onclick: () => { S.allPieces = false; find = ""; draw(); document.querySelector(".pz-cards").scrollTop = 0; } }, "← Only the big ones"), search,
    own.length ? [h("h2", {}, "Yours"), own.map(one)] : "", boxes.length ? [h("h2", {}, "Again and again"), boxes.map(([name, b]) => boxCard(name, b))] : "", groups,
    all.length || own.length || boxes.length ? "" : h("p", { class: "muted small" }, `Nothing has "${find}" in it.`),
    h("h2", {}, "Make a piece of your own"), h("div", { class: "pz-make" }, h("button", { type: "button", class: "btn small", title: "A piece that runs a program on this PC", onclick: () => newPiece("tool") }, "One that runs a program"),
      h("button", { type: "button", class: "btn small", title: "One step that the model does", onclick: () => newPiece("step") }, "One that the model does"))];
}

const dragged = (name, label, off) => ({ draggable: S.edit || off ? null : "true",
  ondragstart: (e) => { drag.what = { add: name }; e.dataTransfer.setData("text/plain", label); e.dataTransfer.effectAllowed = "copy"; document.body.classList.add("pz-dragging"); },
  ondragend: () => { drag.what = null; document.body.classList.remove("pz-dragging"); } });
const button = (name, label, about, off = false, why = "") => h("button", { type: "button", class: "pz-add", "data-k": "add:" + name, "aria-label": `Add ${label}`, "aria-disabled": off ? "true" : null, title: S.edit ? "Close the open piece first" : off ? why : "Click to add it",
  onclick: () => add(name) }, h("b", {}, label), h("span", { class: "muted small" }, about));

/** One of the few big ones. */
const big = (b) => (b.name.startsWith("box:") || S.cards[b.name] ? h("div", { class: `pz-card big i-${b.icon}`, ...dragged(b.name, labelOf(b.name)) }, tab(b.icon), button(b.name, BOXES[b.name]?.label || S.cards[b.name].label, b.say)) : "");
/** The coloured square with a picture. */
export function tab(name) { const el = h("span", { class: `pz-tab i-${name}` }); el.innerHTML = ICONS[name]; return el; }

function one(c) {
  const fit = S.edit ? { ok: true, why: "" } : fitAt(c, S.flow.rows, S.spot.list, S.spot.at, S.cards, S.facts, S.flow.given, editing());
  const seen = more === c.name, needs = needsOf(c), flow = c.own && "chain" in c.do;
  return h("div", { class: `pz-card i-${iconOf(c)}` + (fit.never ? " dim" : ""), ...dragged(c.name, c.label, fit.never) },
    tab(iconOf(c)), button(c.name, c.label, c.about.replace(/^Whole job: /, ""), fit.never, fit.why),
    flow ? h("button", { type: "button", class: "btn small", "data-k": "open:" + c.name, title: "Look at it, change it or run it", onclick: () => open(c.name) }, "Open") : "",
    h("button", { type: "button", class: "pz-more", "data-k": "more:" + c.name, "aria-expanded": String(seen), title: "More", "aria-label": `More about ${c.label}`, onclick: () => { more = seen ? "" : c.name; draw(); } }, seen ? "▴" : "▾"), seen ? details(c, needs) : "");
}

/** " (.mp3 .wav)" */
export const kindOf = (ext) => (ext?.length ? ` (${ext.slice(0, 3).join(" ")}${ext.length > 3 ? " …" : ""})` : "");
/** The pieces of a workflow in one line, boxes in brackets. */
export const row = (rows) => rows.map((r) => (r.loop ? `repeat (${row(r.loop)})` : r.each ? `for each (${row(r.each)})` : labelOf(r.use))).join(" → ");

const boxCard = (name, b) => { const id = name === "box:each" ? "each" : "loop"; return h("div", { class: `pz-card i-${id}`, ...dragged(name, b.label) }, tab(id), button(name, b.label, b.about)); };

function details(c, needs) {
  const flow = "chain" in c.do, job = "job" in c.do, btn = (text, run, title = "") => h("button", { type: "button", class: "btn small", title, onclick: run }, text);
  return h("div", { class: "pz-details small" }, h("p", {}, c.about),
    needs.length ? h("div", {}, h("b", {}, "Needs: "), needs.map(([, s]) => `${S.facts.types[s.type].short}, ${s.about || ""}${s.optional ? " (only if there)" : ""}`).join("; ")) : "",
    h("div", {}, h("b", {}, "Gives: "), S.facts.types[c.out].about),
    flow ? h("div", {}, h("b", {}, "Steps: "), row(c.do.chain)) : "",
    c.used_by.length ? h("div", {}, h("b", {}, "Used by: "), c.used_by.map(labelOf).join(", ")) : "",
    h("div", { class: "muted" }, c.own ? `Yours, version ${c.version}` + (c.saved ? `, saved ${c.saved}` : "") + (c.replaces ? ". It takes the place of the one that came with the app." : "") : c.by === "tool" ? "Made by the app from a tool that is switched on" : "Came with the app"),
    h("div", { class: "row" }, c.own ? btn(flow ? "Open" : "Change", () => open(c.name)) : "",
      job ? "" : flow || !c.own ? (flow ? "" : btn("Make my own copy", () => copy(c.name), "Your own copy; this one stays as it is")) : btn("Copy", () => copy(c.name)),
      c.own ? btn("Take out", () => drop(c.name)) : ""));
}
