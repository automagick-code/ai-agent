// Pieces page, middle: the workflow as a row of pieces from top to bottom, with where each input from and what does not fit yet.
import { h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, add, changed, draw, editing, end, newFlow, refocus, setRows, typed, useTemplate } from "./pieces.js";
import { drag, kindOf, plug, tab } from "./pieces_list.js";
import { askBox, undo } from "./pieces_ask.js";
import { bigOf, example, iconOf } from "./pieces_big.js";
import { runBar } from "./pieces_run.js";
import { textField, withChips } from "./pieces_text.js";
import { TEMPLATES } from "./pieces_templates.js";

let openAt = "", hot = "", by = { all: [] };           // openAt ("More" is open), hot: the key of a row ("1.loop.0"); by: the problems by row

export function drawFlow(note) {
  const flow = S.flow, rows = flow.rows;
  by = L.byRow(S.seen?.problems, rows);
  const all = by.all.filter((p) => rows.length || S.showAll), undoing = S.undo ? h("button", { type: "button", class: "btn small", "data-k": "undo", onclick: undo }, "Undo") : "";
  return [h("div", { class: "page-head" }, h("h1", {}, flow.saved ? L.labelOf(flow.saved) : "Make a workflow"), rows.length ? h("button", { type: "button", class: "btn small", "data-k": "new", onclick: newFlow }, "Start a new one") : ""),
    rows.length ? "" : h("p", { class: "muted" }, "A workflow is a list of steps that the app does for you, from top to bottom. Make it once, use it as often as you like."),
    askBox(), undoing ? h("div", { class: "row" }, note, undoing) : note,
    L.usesSubject(rows) ? h("p", { class: "muted small pz-legend" }, h("span", { class: "pz-sub" }, "the subject"), " is what you type each time you start it, for example \"quiet hard drives\".") : "",
    rows.length ? h("div", { class: "pz-flow", role: "list", "aria-label": "The steps" }, listOf([]))
      : h("div", { class: "pz-starts" }, h("h2", {}, "Or start from an example"), TEMPLATES.map((t, i) => h("button", { type: "button", class: "pz-start", "data-k": "start" + i, onclick: () => useTemplate(i) }, h("b", {}, t.title), h("span", { class: "muted small" }, t.about)))),
    all.map(problem),
    S.seen?.extras && rows.length ? h("div", { class: "pz-tip small" }, h("span", {}, "Works as it is. Safer: "), h("button", { type: "button", class: "btn small", "data-k": "extras", onclick: () => take(S.seen.extras) }, S.seen.extras.say)) : "",
    rows.length ? runBar((S.seen?.problems || []).length) : ""];
}

const take = (fix) => { const rows = fix.rows.map(L.toRow); setRows({ rows, lost: [] }, fix.say); if (!S.spot.list.length) S.spot = end(); };
const problem = (p) => h("div", { class: "pz-bad small", role: "note" }, h("span", {}, p.text), p.fix ? h("button", { type: "button", class: "btn small", onclick: () => take(p.fix) }, p.fix.say) : "");

// ---------- a list of pieces (the workflow itself, or what a box holds), with the gaps where the next piece goes ----------
const listOf = (list) => L.listAt(S.flow.rows, list).flatMap((r, i) => [gap(list, i), L.boxKind(r) ? box(r, [...list, i]) : rowBox(r, [...list, i])]).concat(gap(list, L.listAt(S.flow.rows, list).length));

function gap(list, at) {
  const empty = !L.listAt(S.flow.rows, list).length, here = S.spot.at === at && S.spot.list.join(".") === list.join(".");
  const over = (e) => { if (drag.what) { e.preventDefault(); e.currentTarget.classList.add("over"); } };
  return h("button", { type: "button", class: "pz-gap" + (here ? " here" : "") + (empty ? " empty" : ""), "data-k": "gap" + [...list, at].join("."), "aria-pressed": String(here), ondragover: over, ondragenter: over,
    ondragleave: (e) => e.currentTarget.classList.remove("over"), ondrop: (e) => dropAt(e, list, at), onclick: () => { S.spot = { list, at }; S.fresh = ""; draw(); }, title: "The next one goes here" },
  h("span", {}, empty ? (list.length ? (here ? "Now click on the left what it should do here." : "Nothing in here yet. Click here, then a piece on the left.") : "Click a piece on the left.") : here ? (at ? "Click on the left what comes next" : "Click on the left what comes first") : "+ put something here"));
}
function dropAt(e, list, at) {
  e.preventDefault();
  e.stopPropagation();
  const w = drag.what;
  drag.what = null;
  document.body.classList.remove("pz-dragging");
  if (w?.add) add(w.add, { list, at }); else if (w?.row) go(w.row, list, at);
}
/** A piece itself takes a drop too: its upper half means before it, its lower half after it. A box: its title means before it. */
const below = (e) => { const r = e.currentTarget.getBoundingClientRect(); return e.clientY > r.top + r.height / 2; };
const onto = (path, whole = true) => ({ ondragover: (e) => { if (!drag.what) return; e.preventDefault(); e.stopPropagation(); const b = whole && below(e); e.currentTarget.classList.toggle("after", b); e.currentTarget.classList.toggle("before", !b); },
  ondragleave: (e) => e.currentTarget.classList.remove("before", "after"), ondrop: (e) => drag.what && dropAt(e, path.slice(0, -1), path.at(-1) + (whole && below(e) ? 1 : 0)) });
const held = (path, name) => ({ draggable: "true", ondragstart: (e) => { e.stopPropagation(); drag.what = { row: path }; e.dataTransfer.setData("text/plain", name); e.dataTransfer.effectAllowed = "move"; document.body.classList.add("pz-dragging"); },
  ondragend: () => { drag.what = null; document.body.classList.remove("pz-dragging"); } });
function go(path, list, at, focus = ["grip"]) {
  const got = L.move(S.flow.rows, path, list, at, S.facts.outside);
  if (got.at === path) return;
  openAt = S.fresh = "";
  S.spot = { list: got.at.slice(0, -1), at: got.at.at(-1) + 1 };
  setRows(got, `Moved to step ${L.numberOf(got.rows, got.at)}`).then(() => refocus(...focus.map((k) => `row${got.at.join(".")}:${k}`)));
}
const step = (path, by) => { const to = L.nextPlace(S.flow.rows, path, by); if (to) go(path, to.list, to.at, by < 0 ? ["up", "down"] : ["down", "up"]); };
const takeOut = (path) => { const got = L.remove(S.flow.rows, path, S.facts.outside); S.spot = { list: path.slice(0, -1), at: path.at(-1) }; openAt = S.fresh = ""; setRows(got, "Taken out").then(() => refocus("gap" + path.join("."))); };
/** The buttons on a piece or box. more: those in the middle. */
function icons(path, name, more = "", sure = () => true) {
  const key = path.join("."), rows = S.flow.rows;
  const icon = (id, sign, title, run, off = false) => h("button", { type: "button", class: "pz-ico", "data-k": `row${key}:${id}`, title, "aria-label": `${title}: ${name}`, disabled: off, onclick: run }, sign);
  const way = (by) => { const to = L.nextPlace(rows, path, by); return !to ? "" : to.list.length > path.length - 1 ? " (into the box)" : to.list.length < path.length - 1 ? " (out of the box)" : ""; };
  return h("span", { class: "pz-icons" }, icon("up", "↑", "Move up" + way(-1), () => step(path, -1), !L.nextPlace(rows, path, -1)), icon("down", "↓", "Move down" + way(1), () => step(path, 1), !L.nextPlace(rows, path, 1)), more ? more(icon) : "",
    icon("del", "✕", "Take out", () => sure() && takeOut(path)));
}

// ---------- a box: its title reads as a sentence ----------
function box(row, path) {
  const key = path.join("."), kind = L.boxKind(row), bad = by[key] || [], wired = wiredAt(path), set = (part) => { S.flow.rows = L.setAt(S.flow.rows, path, { ...L.listAt(S.flow.rows, path), ...part }); };
  const most = h("input", { type: "number", min: "1", max: kind === "loop" ? "10" : "30", value: row.max, "data-k": `row${key}:max`, "aria-label": kind === "loop" ? "How many times at most" : "How many lines at most",
    onchange: (e) => { set({ max: Math.max(1, Math.min(kind === "loop" ? 10 : 30, Math.round(Number(e.target.value)) || 1)) }); changed(); } });
  const until = (v) => { const last = row.loop.at(-1), swap = last && { run_tests: v === "yes" && L.BOXES["box:yes"], ask_user: v === "passed" && L.BOXES["box:passed"] }[last.use];     // the end piece goes with it
    set({ until: v, ...(swap ? { loop: [...row.loop.slice(0, -1), swap.make().loop[0]] } : {}) }); changed(); };
  const list = kind === "each" && wired?.from?.list ? L.pathOf(S.flow.rows, path, wired.from.list) : null, giver = list && L.listAt(S.flow.rows, list);
  const seen = openAt === key, times = `${row.max} time${row.max > 1 ? "s" : ""}`;
  const say = kind === "each" ? `Do this for each part${giver ? ` from step ${L.numberOf(S.flow.rows, list)}` : ""}` : row.until === "yes" ? `Repeat this until I say yes` : `Repeat this until the tests pass`;
  const more = !seen ? "" : h("div", { class: "pz-rowmore small" }, kind === "each" ? h("label", {}, "At most ", most, " parts") : [h("label", {}, "Stop when ", h("select", { "data-k": `row${key}:until`, "aria-label": "When it stops", onchange: (e) => until(e.target.value) }, [["passed", "the tests at the end pass"], ["yes", "I say yes"]].map(([v, t]) => h("option", { value: v, selected: v === row.until }, t)))), h("label", {}, ", or after ", most, " times")]);
  const name = kind === "each" ? "Do for each" : "Repeat", filled = (rows, words) => !rows?.length || confirm(words);
  const down = row.detour ? h("div", { class: "pz-down" }, h("div", { class: "pz-box-top" }, h("span", { class: "pz-say" }, h("b", {}, `Still not right after ${times}?`), " Do this once, then try the steps above again."),
    h("button", { type: "button", class: "pz-ico", title: "Take this part out", "aria-label": "Take this part out", "data-k": `row${key}:nodown`, onclick: () => { if (!filled(row.detour, "Take this part out, with the steps in it?")) return; set({ detour: undefined }); if (S.spot.list.join(".").startsWith(`${key}.detour`)) S.spot = end(); changed().then(() => refocus(`row${key}:down1`)); } }, "✕")),
  listOf([...path, "detour"]))
    : kind === "loop" && seen ? h("div", {}, h("button", { type: "button", class: "btn small pz-addown", "data-k": `row${key}:down1`, onclick: () => { set({ detour: [] }); S.spot = { list: [...path, "detour"], at: 0 }; changed().then(() => refocus(`gap${key}.detour.0`)); } }, `+ Do something else when it still fails after ${times}`), h("span", { class: "muted small" }, "  Without it the app asks you.")) : "";
  const empty = !L.held(row).length;                  // the gap in it says what to do
  return h("div", { class: "pz-box k-" + kind + (bad.length && !empty ? " bad" : ""), role: "listitem", "data-row": key },
    h("div", { class: "pz-box-top", ...held(path, name), ...onto(path, false) }, numberTag(path), tab(kind), h("b", { class: "pz-say" }, say + ":"), moreButton(key, name),
      icons(path, name, (icon) => (seen ? icon("open", "⊟", "Take the frame away, keep the steps in it", () => { S.spot = end(); setRows(L.unwrap(S.flow.rows, path, S.facts.outside), "The frame is gone, its steps are still there").then(() => refocus(`row${key}:grip`)); }, empty) : ""),
        () => filled([...L.held(row), ...(row.detour || [])], "Take it out, with the steps in it?"))), more,
    h("div", { class: "pz-in", role: "list" }, listOf([...path, kind])), down, empty ? "" : bad.map(problem));
}
const wiredAt = (path) => L.listAt(S.seen?.wired, path);

// ---------- one piece ----------
const numberTag = (path) => h("span", { class: "pz-num", "data-k": `row${path.join(".")}:grip`, tabindex: "-1" }, L.numberOf(S.flow.rows, path) + (path.length > 1 ? "" : "."));
const moreButton = (key, name) => h("button", { type: "button", class: "pz-moreb small", "data-k": `row${key}:more`, "aria-expanded": String(openAt === key), "aria-label": `More: ${name}`, onclick: () => { openAt = openAt === key ? "" : key; draw(); } }, openAt === key ? "Less" : "More");
function rowBox(row, path) {
  const key = path.join("."), card = S.cards[row.use], bad = by[key] || [], name = L.labelOf(row.use), seen = openAt === key;
  const now = () => L.listAt(S.flow.rows, path), set = (part) => { S.flow.rows = L.setAt(S.flow.rows, path, { ...now(), ...part }); };
  let words = "";
  if (card?.in.what) {
    const field = textField(`row${key}:what`, row.what, { label: name, placeholder: "For example: " + example(row.use), onInput: (v) => { set({ what: v }); typed(); } });
    words = withChips(field, path.includes("each") ? ["item"] : row.use === "ask_user" && row.what ? [] : ["what"], (v) => { set({ what: v }); changed().then(() => refocus(`row${key}:what`)); });
  }
  return h("div", { class: "pz-row" + (bad.length ? " bad" : "") + (hot === key ? " hot" : ""), role: "listitem", "data-row": key, ...onto(path) },
    h("div", { class: "pz-row-top", ...held(path, name) }, numberTag(path), tab(iconOf(card, row.use)), h("b", { class: "pz-row-name", title: bigOf(row.use)?.say || card?.about || "" }, name + (words ? ":" : "")),
      words ? h("div", { class: "pz-what" }, words) : h("span", { class: "pz-space" }), moreButton(key, name), icons(path, name)),
    bad.slice(0, 1).map(problem), seen && card ? rowMore(row, path, card, name, now, set) : "");
}
/** Behind "More": what it does, another piece in its place, and what it uses and gives. */
function rowMore(row, path, card, name, now, set) {
  const other = L.swaps(row.use, S.cards, editing()).filter((c) => !S.facts.inner.includes(c.name)), needs = L.needsOf(card), wired = wiredAt(path);
  return h("div", { class: "pz-rowmore small" }, h("p", { class: "muted" }, card.about.replace(/^Whole job: /, "")),
    needs.map(([slot, spec]) => wire(row, path, slot, spec, wired, now, set)),
    h("div", { class: "row" }, plug("gives", card.out, kindOf(card.out_ext)), h("span", { class: "muted" }, "to the steps below it")),
    other.length ? h("div", { class: "pz-swap" }, h("span", {}, "Use another one here: "), other.map((c) => h("button", { type: "button", class: "btn small", title: c.about,
      onclick: () => { openAt = ""; S.flow.rows = L.swap(S.flow.rows, path, c.name, S.cards); changed(`${c.label} is step ${L.numberOf(S.flow.rows, path)} now`); } }, c.label + (c.own ? " (yours)" : "")))) : "");
}

/** One input: what it needs and where that from; only pieces above it that fit are offered. */
function wire(row, path, slot, spec, wired, now, set) {
  const key = path.join("."), rows = S.flow.rows, from = L.sourceOf(row, wired, slot, spec), can = L.sources(rows, path, spec, S.cards, S.facts);
  const given = Object.entries(S.flow.given).filter(([name, s]) => name !== "what" && S.facts.fits[s.type][spec.type]);
  const source = from.n ? L.pathOf(rows, path, from.n) : null, giver = source && L.listAt(rows, source);
  const called = giver ? `step ${L.numberOf(rows, source)}, ${L.labelOf(L.outCard(giver, S.cards)?.name)}${from.n < 0 ? "" : ""}` : "";
  const auto = from.auto && from.how === "from" ? called : from.auto && from.how === "blank" ? "from your words" : spec.optional ? "goes without" : "nothing yet";
  const value = from.auto ? "auto" : from.how === "words" ? "words" : from.how === "start" ? "s:" + from.text : "p:" + from.n;
  const opt = (v, text) => h("option", { value: v, selected: v === value }, text);
  const pick = h("select", { "data-k": `row${key}:${slot}`, "aria-label": `Where ${spec.about || slot} from`,
    onchange: (e) => {
      const v = e.target.value, fill = { ...now().fill }, src = { ...now().from };
      delete fill[slot]; delete src[slot];
      if (v === "words") fill[slot] = ""; else if (v.startsWith("s:")) fill[slot] = `{${v.slice(2)}}`; else if (v.startsWith("p:")) src[slot] = Number(v.slice(2));
      set({ fill, from: src });
      changed().then(() => v === "words" && refocus(`row${key}:${slot}:text`));
    } }, opt("auto", from.auto ? `The app picks: ${auto}` : "The app picks"), can.map((s) => opt("p:" + s.n, `Step ${s.number}, ${s.label}`)), given.map(([name]) => opt("s:" + name, `What it is given: ${name}`)),
    value.startsWith("p:") && from.n && !can.some((s) => s.n === from.n) ? opt(value, called ? `${called[0].toUpperCase()}${called.slice(1)} (does not fit)` : "A step that is not above it") : "",
    value.startsWith("s:") && !given.some(([n]) => n === from.text) ? opt(value, L.blankName(from.text)) : "", opt("words", "My own words…"), spec.optional ? opt("p:0", "Nothing") : "");
  const light = (on) => { hot = on; document.querySelectorAll("[data-row]").forEach((el) => el.classList.toggle("hot", !!on && el.dataset.row === on)); };
  const line = h("div", { class: "pz-wire" + (from.how === "wrong" ? " bad" : ""), onmouseenter: () => light(source ? source.join(".") : ""), onmouseleave: () => light("") },
    plug("needs", spec.type, kindOf(spec.ext)), h("span", { class: "small pz-wire-about" }, spec.about || slot, spec.optional ? h("span", { class: "muted" }, " (not required)") : ""), h("span", { class: "muted small" }, "from"), pick);
  if (from.how === "words") {
    const put = (v) => set({ fill: { ...now().fill, [slot]: v } });
    line.append(...withChips(textField(`row${key}:${slot}:text`, from.text, { label: spec.about || slot, placeholder: spec.type === "file" || spec.type === "folder" ? "C:\\Users\\me\\notes.txt" : "type it here", onInput: (v) => { put(v); typed(); } }),
      path.includes("each") ? ["item"] : ["what"], (v) => { put(v); changed().then(() => refocus(`row${key}:${slot}:text`)); }));
  }
  return line;
}
