// Pieces page, middle: the workflow as a row of pieces from top to bottom, with where each input comes from and what does not fit yet.
import { h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, add, changed, draw, editing, refocus, setRows, typed } from "./pieces.js";
import { drag, plug } from "./pieces_list.js";
import { field, foot, slotsEditor } from "./pieces_parts.js";

let swapAt = -1, hot = 0;

export function drawFlow(note) {
  const flow = S.flow, rows = flow.rows, by = L.byRow(S.seen?.problems, rows.length), out = S.cards[rows.at(-1)?.use]?.out;
  const all = by.all.filter((p) => rows.length || S.showAll);
  return [h("div", { class: "page-head" }, h("h1", {}, flow.saved ? L.labelOf(flow.saved) : "New workflow"), flow.dirty ? h("span", { class: "muted small" }, "not saved yet") : ""),
    h("p", { class: "muted small" }, "Click a piece on the left, or drag it here. Each piece hands its result to the ones below it."),
    note, headBox(flow),
    h("div", { class: "pz-flow", role: "list", "aria-label": "The pieces of this workflow" },
      h("div", { class: "pz-end" }, h("b", {}, "Start"), h("span", { class: "muted small" }, "what you ask in the chat"), Object.entries(flow.given).filter(([s]) => s !== "what").map(([s, spec]) => plug("gives", spec.type, `: ${s}`))),
      rows.flatMap((r, i) => [gap(i), rowBox(r, i, by[i] || [])]), gap(rows.length, !rows.length),
      rows.length ? h("div", { class: "pz-end" }, h("b", {}, "Done"), h("span", { class: "muted small" }, "the workflow gives"), out ? plug("gives", out) : "") : ""),
    all.map(problem),
    S.seen?.extras ? h("div", { class: "pz-tip small" }, h("span", {}, "Works as it is. Safer: "), h("button", { type: "button", class: "btn small", "data-k": "extras", onclick: () => take(S.seen.extras) }, S.seen.extras.say)) : "",
    foot((S.seen?.problems || []).length)];
}

const take = (fix) => { S.spot = fix.rows.length; setRows({ rows: fix.rows.map((r) => ({ ...L.newRow(r.use, r.what || ""), fill: r.fill || {}, from: r.from || {} })), lost: [] }, fix.say); };
const problem = (p) => h("div", { class: "pz-bad small", role: "note" }, h("span", {}, p.text), p.fix ? h("button", { type: "button", class: "btn small", onclick: () => take(p.fix) }, p.fix.say) : "");

function headBox(flow) {
  const bad = (id) => (S.seen?.card || []).filter((p) => p.field === id && (S.showAll || flow[id])).map((p) => p.text);
  const short = L.shortWords(flow.words);
  return h("div", { class: "perm-card pz-head" },
    field("Name", "For example: Weekly report. You can start it in the chat by this name.", h("input", { "data-k": "name", value: flow.shown ?? L.labelOf(flow.name), maxlength: "60",
      oninput: (e) => { flow.shown = e.target.value; flow.name = L.slug(e.target.value); typed(); } }), bad("name")),
    flow.saved && flow.name !== flow.saved ? h("p", { class: "small muted" }, `Saving makes a new workflow with this name; "${L.labelOf(flow.saved)}" stays as it is.`) : "",
    field("What it does, in one line", "For example: Looks up prices, checks them and writes a table.", h("input", { "data-k": "about", value: flow.about, maxlength: "300", oninput: (e) => { flow.about = e.target.value; typed(); } }), bad("about")),
    h("details", { open: S.headOpen || null, ontoggle: (e) => { S.headOpen = e.target.open; } }, h("summary", { class: "small", "data-k": "headmore" }, "More: words that start it, things it must be given"),
      field("Other words that start it", "Separate them with a comma. For example: price check, compare prices", h("input", { "data-k": "words", value: flow.words, oninput: (e) => { flow.words = e.target.value; typed(); } }),
        short.length ? [`Too short, the app skips words of 3 letters or less: ${short.join(", ")}`] : []),
      slotsEditor(flow.given, "What it is given", "Your request always comes along. Add something here only when this workflow must also get a file, facts or so from a piece before it. It then works inside another workflow, but not from the chat, unless you tick \"can be missing\".",
        (given, was, name) => { flow.given = given; if (was && name) flow.rows = L.renameBlank(flow.rows, was, name); changed(); })));
}

// ---------- the gaps: where the next piece goes ----------
function gap(at, empty = false) {
  const over = (e) => { if (drag.what) { e.preventDefault(); e.currentTarget.classList.add("over"); } };
  const here = S.spot === at;
  return h("button", { type: "button", class: "pz-gap" + (here ? " here" : "") + (empty ? " empty" : ""), "data-k": "gap" + at, "aria-pressed": String(here), ondragover: over, ondragenter: over,
    ondragleave: (e) => e.currentTarget.classList.remove("over"), ondrop: (e) => dropAt(e, at), onclick: () => { S.spot = at; draw(); }, title: "The next piece goes here" },
  h("span", {}, empty ? "Nothing here yet. Click a piece on the left, for example \"Find in files\" or \"Search web\"." : here ? "The next piece goes here" : "+ add here"));
}
function dropAt(e, at) {
  e.preventDefault();
  const w = drag.what;
  drag.what = null;
  document.body.classList.remove("pz-dragging");
  if (w?.add) add(w.add, at); else if (w?.row != null) go(w.row, at);
}
/** A piece itself takes a drop too: its upper half means before it, its lower half after it. */
const below = (e) => { const r = e.currentTarget.getBoundingClientRect(); return e.clientY > r.top + r.height / 2; };
const onto = (i) => ({ ondragover: (e) => { if (!drag.what) return; e.preventDefault(); const b = below(e); e.currentTarget.classList.toggle("after", b); e.currentTarget.classList.toggle("before", !b); },
  ondragleave: (e) => e.currentTarget.classList.remove("before", "after"), ondrop: (e) => drag.what && dropAt(e, below(e) ? i + 1 : i) });
function go(at, to) {
  const got = L.move(S.flow.rows, at, to), now = to > at ? to - 1 : to;
  if (now === at) return Promise.resolve();
  S.spot = S.flow.rows.length;
  return setRows(got, `Moved to place ${now + 1}`).then(() => refocus(`row${now}:grip`));
}
const step = (at, by) => { const now = at + by; go(at, by < 0 ? at - 1 : at + 2).then(() => refocus(`row${now}:${by < 0 ? "up" : "down"}`, `row${now}:${by < 0 ? "down" : "up"}`)); };

// ---------- one piece ----------
function rowBox(row, i, bad) {
  const card = S.cards[row.use], wired = S.seen?.wired?.[i], last = S.flow.rows.length - 1, set = (part) => { S.flow.rows[i] = { ...S.flow.rows[i], ...part }; };
  const icon = (key, sign, title, run, off = false) => h("button", { type: "button", class: "pz-ico", "data-k": `row${i}:${key}`, title, "aria-label": `${title}: ${L.labelOf(row.use)}`, disabled: off, onclick: run }, sign);
  const other = card ? L.swaps(row.use, S.cards, editing()) : [];
  const box = h("div", { class: "pz-row" + (bad.length ? " bad" : "") + (hot === i + 1 ? " hot" : ""), role: "listitem", "data-row": String(i + 1), ...onto(i) },
    h("div", { class: "pz-row-top", draggable: "true",
      ondragstart: (e) => { drag.what = { row: i }; e.dataTransfer.setData("text/plain", L.labelOf(row.use)); e.dataTransfer.effectAllowed = "move"; document.body.classList.add("pz-dragging"); },
      ondragend: () => { drag.what = null; document.body.classList.remove("pz-dragging"); } },
    h("span", { class: "pz-num", "data-k": `row${i}:grip`, tabindex: "-1" }, String(i + 1)), h("div", { class: "pz-row-name" }, h("b", {}, L.labelOf(row.use)), h("span", { class: "muted small clamp", title: card?.about || "" }, card?.about || "")),
    icon("up", "↑", "Move up", () => step(i, -1), i === 0), icon("down", "↓", "Move down", () => step(i, 1), i === last),
    icon("swap", "⇄", other.length ? "Put another piece here that needs and gives the same" : "No other piece needs and gives the same", () => { swapAt = swapAt === i ? -1 : i; draw(); }, !other.length),
    icon("del", "✕", "Take out", () => { if (S.spot > i) S.spot--; setRows(L.remove(S.flow.rows, i), "Taken out").then(() => refocus(`gap${i}`)); })),
    swapAt === i && other.length ? h("div", { class: "pz-swap small" }, h("span", {}, "Put here instead: "), other.map((c) => h("button", { type: "button", class: "btn small", title: c.about,
      onclick: () => { swapAt = -1; S.flow.rows = L.swap(S.flow.rows, i, c.name, S.cards); changed(`${c.label} is at place ${i + 1} now`); } }, c.label + (c.own ? " (yours)" : "")))) : "",
    card?.in.what ? whatBox(row, i, set) : "",
    L.needsOf(card).map(([slot, spec]) => wire(row, i, slot, spec, wired, set)),
    bad.map(problem),
    card ? h("div", { class: "pz-out" }, plug("gives", card.out)) : "");
  return box;
}

function whatBox(row, i, set) {
  const text = h("textarea", { "data-k": `row${i}:what`, rows: "1", "aria-label": "What exactly should it do?", placeholder: "What exactly? For example: " + example(row.use) });
  text.value = row.what;
  text.oninput = () => { set({ what: text.value }); typed(); };
  return h("div", { class: "pz-what" }, text, row.what.includes("{what}") ? h("span", { class: "muted small" }, "{what} = your request in the chat")
    : !row.what.trim() ? "" : h("button", { type: "button", class: "btn small", "data-k": `row${i}:ask`, title: "Puts {what} in: what you ask in the chat goes there", onclick: () => { set({ what: `${S.flow.rows[i].what} {what}`.trim() }); changed().then(() => refocus(`row${i}:what`)); } }, "+ my request"));
}
const EXAMPLE = { find_in_files: "where the loan period is set", explain: "why the date is wrong", search_web: "prices of 12 TB hard drives", check_facts: "the prices and the shop names", choose: "which drive to buy",
  plan_work: "how to add a print button", ask_user: "which folder to use", change_files: "set the loan period to 21 days", write_file: "docs/PRICES.md with a table of the prices", write_tests: "tests for the new print button",
  draft: "a short message to the team about the new rule", run_script: "tools/report.py with last month's data" };
const example = (use) => EXAMPLE[use] || "last month's report";

/** One input: what it needs and where that comes from; only pieces above it that fit are offered. */
function wire(row, i, slot, spec, wired, set) {
  const from = L.sourceOf(row, wired, slot, spec), can = L.sources(S.flow.rows, i, spec, S.cards, S.facts);
  const given = Object.entries(S.flow.given).filter(([name, s]) => name !== "what" && S.facts.fits[s.type][spec.type]);
  const auto = from.auto && from.how === "from" ? `piece ${from.n}, ${L.labelOf(S.flow.rows[from.n - 1]?.use)}` : from.auto && from.how === "blank" ? "the model fills it in from your request" : spec.optional ? "goes without" : "nothing yet";
  const value = from.auto ? "auto" : from.how === "words" ? "words" : from.how === "start" ? "s:" + from.text : "p:" + from.n;
  const opt = (v, text) => h("option", { value: v, selected: v === value }, text);
  const pick = h("select", { "data-k": `row${i}:${slot}`, "aria-label": `Where ${spec.about || slot} comes from`,
    onchange: (e) => {
      const v = e.target.value, fill = { ...S.flow.rows[i].fill }, src = { ...S.flow.rows[i].from };
      delete fill[slot]; delete src[slot];
      if (v === "words") fill[slot] = ""; else if (v.startsWith("s:")) fill[slot] = `{${v.slice(2)}}`; else if (v.startsWith("p:")) src[slot] = Number(v.slice(2));
      set({ fill, from: src });
      changed().then(() => v === "words" && refocus(`row${i}:${slot}:text`));
    } }, opt("auto", from.auto ? `Automatic: ${auto}` : "Automatic"), can.map((s) => opt("p:" + s.n, `Piece ${s.n}, ${s.label}`)), given.map(([name]) => opt("s:" + name, `What the workflow is given: ${name}`)),
    value.startsWith("p:") && !can.some((s) => s.n === from.n) ? opt(value, `Piece ${from.n} (does not fit)`) : "", value.startsWith("s:") && !given.some(([n]) => n === from.text) ? opt(value, `{${from.text}}`) : "", opt("words", "My own words…"));
  const light = (on) => { hot = on; document.querySelectorAll(".pz-row").forEach((el) => el.classList.toggle("hot", !!on && el.dataset.row === String(on))); };
  const box = h("div", { class: "pz-wire" + (from.how === "wrong" ? " bad" : ""), onmouseenter: () => light(from.how === "from" ? from.n : 0), onmouseleave: () => light(0) },
    plug("needs", spec.type), h("span", { class: "small pz-wire-about" }, spec.about || slot, spec.optional ? h("span", { class: "muted" }, " (not required)") : ""), h("span", { class: "muted small" }, "comes from"), pick);
  if (from.how === "words") {
    const text = h("input", { "data-k": `row${i}:${slot}:text`, "aria-label": spec.about || slot, placeholder: spec.type === "file" || spec.type === "folder" ? "a path, for example C:\\Users\\me\\notes.txt" : "type it here" });
    text.value = from.text;
    text.oninput = () => { set({ fill: { ...S.flow.rows[i].fill, [slot]: text.value } }); typed(); };
    box.append(text);
  }
  return box;
}
