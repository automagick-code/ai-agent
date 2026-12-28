// ARRANGE (his word 12-27 11:52): he moves things around himself, without any programming: rows and headings on a page, pages and groups in the menu, headings of his own. Kept in settings.json under "layout".
// Pages draw themselves as always; right after that this puts what is there into his order. What he never moved, and what a new version brings, stays where the app puts it, so nothing can get lost.
// layout = { pages: { "view/sub": { order: [headings], own: [headings of his], rows: { heading: [rows] } } }, menu: [{ name, own, pages: [names] }] }
import { api, h } from "./api.js";
import { ask, askText } from "./dialog.js";

export const layout = { pages: {}, menu: [] };
export const mode = { on: false };
let page = "", redrawMenu = () => {}, watching = false, timer = 0, dragged = null;

const HEAD = "h1, .page-head";
const word = (el) => (el ? [...el.childNodes].filter((n) => n.nodeType === 3 || !n.classList?.contains("info-wrap") && !n.classList?.contains("arr")).map((n) => n.textContent).join("") : "").replace(/^[\s\u25b8\u25be]+/, "").replace(/\s*\(\d+\)\s*$/, "").replace(/\s+/g, " ").trim();
const headOf = (el) => (el.matches(HEAD) ? el : !el.matches(".page") && el.children.length && el.firstElementChild?.matches(HEAD) && el.querySelectorAll(`:scope > :is(${HEAD})`).length === 1 ? el.firstElementChild : null);
const nameOf = (head) => word(head.matches("h1") ? head : head.querySelector("h1"));
const rowName = (el) => (el.matches(".perm-row, .with-sub") ? word(el.querySelector(".tool-name") || el.querySelector(".perm-text > b")) : "");
const mine = () => (layout.pages[page] ||= { order: [], own: [], rows: {} });

export async function start(settings, menu) {
  redrawMenu = menu;
  const kept = (await settings).settings.layout;
  if (kept && typeof kept === "object") Object.assign(layout, { pages: kept.pages || {}, menu: Array.isArray(kept.menu) ? kept.menu.map((g) => ({ ...g, pages: (g.pages || []).map((n) => (n === "What it may do" ? "Permissions" : n)) })) : [] });      // its name until 0.20
  redrawMenu();
  apply();
}
function save() { clearTimeout(timer); timer = setTimeout(() => api("/api/appearance", { layout }).catch(() => {}), 300); }

// ---------- the page ----------
/** The parts of a container: each heading with everything below it. What stands before the first heading stays on top. */
function sections(box) {
  const out = [];
  for (const el of [...box.children]) {
    const head = headOf(el);
    if (head) out.push({ name: nameOf(head), head, els: [el] }); else if (out.length) out.at(-1).els.push(el);
  }
  return out;
}
const boxes = () => { const view = document.querySelector(".view:not(.hidden)"); return view ? [...new Set([...view.querySelectorAll(`.page :is(${HEAD}), .page > :is(${HEAD})`)].map((x) => (headOf(x.parentElement) ? x.parentElement.parentElement : x.parentElement)))].filter((b) => b && !b.closest(".page-head, dialog, .perm-card")) : []; };
const cards = (s) => s.els.flatMap((el) => (el.matches(".perm-card") ? [el] : [...el.querySelectorAll(":scope > .perm-card")]));
const rowsIn = (card) => [...card.children].filter((x) => rowName(x));

/** Same things in another order: only touched when it is not so already, for a field he types in would lose the cursor. */
function reorder(parent, now, want) {
  if (now.every((x, n) => x === want[n]) && now.length === want.length) return;
  const mark = document.createComment("");
  if (now.length) now[0].before(mark); else parent.append(mark);
  mark.after(...want);
  mark.remove();
}
function sorted(list, name, order) {
  const at = (x) => { const n = order.indexOf(name(x)); return n; }, known = list.filter((x) => at(x) >= 0).sort((a, b) => at(a) - at(b)), out = [];
  if (!known.length) return list;
  let k = 0;
  for (const x of list) out.push(at(x) >= 0 ? known[k++] : x);      // what he never moved keeps its place
  return out;
}

function applyBox(box) {
  const p = layout.pages[page];
  if (p) {
    let all = sections(box);
    const last = all.at(-1)?.els.at(-1), here = new Set(all.map((s) => s.name)), first = boxes()[0] === box;
    if (first && last) for (const name of [...p.own].reverse()) if (!here.has(name)) last.after(h("div", { class: "page-head tools-head own-head" }, h("h1", {}, name)), h("div", { class: "perm-card own-card" }));
    all = sections(box);
    for (const [name, rows] of Object.entries(p.rows)) {
      const to = all.find((s) => s.name === name), card = to && cards(to)[0];
      if (!card) continue;
      for (const r of rows) { const el = all.flatMap(cards).flatMap(rowsIn).find((x) => rowName(x) === r); if (el && !cards(to).includes(el.parentElement)) { away.push([el, el.parentElement, el.nextSibling]); card.append(el); } }
      for (const c of cards(to)) { const now = rowsIn(c); reorder(c, now, sorted(now, rowName, rows)); }
    }
    for (const s of all) for (const c of cards(s)) if (c.classList.contains("own-card")) { const none = !rowsIn(c).length; if (none !== Boolean(c.querySelector(".arr-none"))) none ? c.append(h("div", { class: "muted small pad-y arr-none" }, "Drag rows in here.")) : c.querySelector(".arr-none").remove(); }
    if (p.order.length) reorder(box, all.flatMap((s) => s.els), sorted(all, (s) => s.name, p.order).flatMap((s) => s.els));
  }
}

/** Before a page draws itself anew: some keep parts of the old page, and a row that lies elsewhere would be gone with it. */
export function home() { for (const [el, card, next] of away.splice(0).reverse()) if (next?.parentElement === card) next.before(el); else card.append(el); }
const away = [];

/** After a page has drawn itself. */
export function apply() {
  if (!page || watching === "busy") return;
  const was = watching; watching = "busy"; eye.disconnect();
  try {
    if (layout.pages[page]) boxes().forEach(applyBox);
    document.querySelectorAll(".arr").forEach((x) => x.remove()); document.querySelectorAll("[draggable=true]").forEach((x) => x.removeAttribute("draggable"));
    if (mode.on) handles();
  } finally { watching = was; look(); }
}
const eye = new MutationObserver(() => apply());
function look() { if (mode.on || layout.pages[page]) document.querySelectorAll(".view .page").forEach((x) => eye.observe(x, { childList: true, subtree: true })); }

/** From the menu: he is on this page now. */
export function here(view, sub) { page = view === "chat" || view === "tools" && sub === "find" ? "" : `${view}/${sub || ""}`; bar(); setTimeout(apply); }

// ---------- while he arranges ----------
/** What stands on the page now becomes his order. */
function keep(box) {
  const p = mine(), all = sections(box);
  p.order = [...all.map((s) => s.name), ...p.order.filter((n) => !all.some((s) => s.name === n))];
  for (const s of all) { const rows = cards(s).flatMap(rowsIn).map(rowName); if (rows.length || p.rows[s.name]) p.rows[s.name] = [...rows, ...(p.rows[s.name] || []).filter((r) => !rows.includes(r) && !all.some((o) => cards(o).flatMap(rowsIn).some((x) => rowName(x) === r)))]; }
  save(); apply();
}
const btn = (label, title, onclick) => h("button", { type: "button", class: "link arr-btn", title, "aria-label": title, onclick: (e) => { e.preventDefault(); e.stopPropagation(); onclick(); } }, label);

function handles() {
  for (const box of boxes()) {
    const all = sections(box);
    all.forEach((s, n) => {
      const to = (by) => { const other = all[n + by]; if (!other) return; if (by < 0) other.els[0].before(...s.els); else other.els.at(-1).after(...s.els); keep(box); }, own = layout.pages[page]?.own.includes(s.name);
      if (all.length > 1) {
        const line = s.head.matches("h1") ? s.head : s.head.querySelector("h1");
        line.append(h("span", { class: "arr" }, btn("\u2191", `Move up: ${s.name}`, () => to(-1)), btn("\u2193", `Move down: ${s.name}`, () => to(1)), own ? btn("Rename", `Rename ${s.name}`, () => rename(s.name)) : "", own ? btn("Remove", `Remove the heading ${s.name}`, () => removeOwn(s.name)) : ""));
        drag(s.head, { kind: "section", box, s }); drop(s.head, box, s, null);
      }
      for (const card of cards(s)) {
        drop(card, box, s, null);
        for (const row of rowsIn(card)) {
          const line = row.matches(".with-sub") ? row.firstElementChild : row;
          line.prepend(h("span", { class: "arr arr-grip", title: "Drag it", "aria-hidden": "true" }, "\u2807"));
          line.append(h("span", { class: "arr" }, btn("\u2191", `Move up: ${rowName(row)}`, () => step(box, all, row, -1)), btn("\u2193", `Move down: ${rowName(row)}`, () => step(box, all, row, 1)), all.length > 1 ? under(box, all, s, row) : ""));
          drag(row, { kind: "row", box, row }); drop(row, box, s, row);
        }
      }
    });
  }
}
/** Straight under another heading, without dragging. */
function under(box, all, s, row) {
  return h("select", { class: "arr-to", "aria-label": `Put under a heading: ${rowName(row)}`, onclick: (e) => e.stopPropagation(), onchange: (e) => { const to = all.find((x) => x.name === e.target.value), card = to && cards(to)[0]; if (!card) return; const there = rowsIn(card); if (there.length) there.at(-1).after(row); else card.prepend(row); keep(box); } },
    h("option", { value: "" }, "Under\u2026"), all.filter((x) => x !== s && cards(x).length).map((x) => h("option", { value: x.name }, x.name)));
}
/** One place up or down; over the edge of a box into the next one. */
function step(box, all, row, by) {
  const list = all.flatMap(cards), card = row.parentElement, rows = rowsIn(card), n = rows.indexOf(row), next = rows[n + by];
  if (next) { if (by < 0) next.before(row); else next.after(row); } else {
    const other = list[list.indexOf(card) + by];
    if (!other) return;
    const there = rowsIn(other);
    if (by < 0) (there.at(-1) ? there.at(-1).after(row) : other.prepend(row)); else (there[0] ? there[0].before(row) : other.prepend(row));
  }
  keep(box);
  const again = [...document.querySelectorAll(`[aria-label="Move ${by < 0 ? "up" : "down"}: ${CSS.escape(rowName(row))}"]`)][0]; again?.focus();
}
function drag(el, what) {
  el.draggable = true;
  el.ondragstart = (e) => { if (!mode.on) return; e.stopPropagation(); dragged = what; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", ""); el.classList.add("arr-moves"); };
  el.ondragend = () => { dragged = null; el.classList.remove("arr-moves"); document.querySelectorAll(".arr-here").forEach((x) => x.classList.remove("arr-here")); };
}
function drop(el, box, s, row) {
  const fits = () => mode.on && dragged && dragged.box === box && (dragged.kind === "row" ? el !== dragged.row : !row);
  el.ondragover = (e) => { if (!fits()) return; e.preventDefault(); e.stopPropagation(); document.querySelectorAll(".arr-here").forEach((x) => x !== el && x.classList.remove("arr-here")); el.classList.add("arr-here"); };
  el.ondrop = (e) => {
    if (!fits()) return;
    e.preventDefault(); e.stopPropagation();
    const r = el.getBoundingClientRect(), below = e.clientY > r.top + r.height / 2;
    if (dragged.kind === "section") { if (dragged.s === s) return; if (below && !el.matches(HEAD)) s.els.at(-1).after(...dragged.s.els); else s.els[0].before(...dragged.s.els); }
    else if (row) { if (below) row.after(dragged.row); else row.before(dragged.row); }
    else { const c = cards(s)[0]; if (!c) return; const there = rowsIn(c); if (el.matches(HEAD) && there[0]) there[0].before(dragged.row); else if (there.length) there.at(-1).after(dragged.row); else c.prepend(dragged.row); }
    keep(box);
  };
}
async function newHead() {
  const name = (await askText("Name of the new heading", ""))?.trim();
  if (!name) return;
  if (boxes().some((b) => sections(b).some((s) => s.name === name))) return void ask("There is a heading with this name on this page.", "OK");
  const box = boxes()[0], p = mine();
  if (!box) return;
  p.order = [name, ...sections(box).map((s) => s.name)]; p.own.push(name); p.rows[name] = []; save(); apply();      // on top, where he sees it
  document.querySelector(".own-head")?.scrollIntoView({ block: "center" });
}
async function rename(name) {
  const to = (await askText("New name", name))?.trim(), p = mine();
  if (!to || to === name || p.rows[to]) return;
  p.own = p.own.map((n) => (n === name ? to : n)); p.order = p.order.map((n) => (n === name ? to : n)); p.rows[to] = p.rows[name] || []; delete p.rows[name];
  save(); fresh();
}
/** Its rows go back to where the app puts them. */
function removeOwn(name) { const p = mine(); p.own = p.own.filter((n) => n !== name); p.order = p.order.filter((n) => n !== name); delete p.rows[name]; save(); fresh(); }
const fresh = () => { document.querySelectorAll(".own-head, .own-card").forEach((x) => x.remove()); document.dispatchEvent(new CustomEvent("page-again")); };

function bar() {
  let el = document.getElementById("arrangeBar");
  if (!mode.on || !page) return void el?.remove();
  if (!el) { el = h("div", { id: "arrangeBar", class: "arrange-bar", role: "status" }); document.body.append(el); }
  const small = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
  el.replaceChildren(h("span", {}, "Arranging: drag rows and headings, or use the arrows. Works in the menu too."), small("New heading here", newHead), small("New group in the menu", newGroup),
    small("This page as it was", async () => { if (await ask("Put this page back to how the app comes?")) { delete layout.pages[page]; save(); fresh(); } }), small("The menu as it was", async () => { if (await ask("Put the menu back to how the app comes?")) { layout.menu = []; save(); redrawMenu(); } }), small("Done", () => turn(false), "primary"));
}
export function turn(on) { mode.on = on; document.body.classList.toggle("arranging", on); bar(); redrawMenu(); apply(); if (!on) eye.disconnect(), look(); }

// ---------- the menu ----------
/** NAV in his order: [[group, pages, own]]. A page the layout does not know stays in its own group. */
export function menu(nav) {
  if (!layout.menu.length) return nav;
  const all = new Map(nav.flatMap(([, pages]) => pages.map((p) => [p[0], p]))), placed = new Set(layout.menu.flatMap((g) => g.pages)), out = [];
  for (const g of layout.menu) {
    const usual = nav.find(([n]) => n === g.name);
    if (!usual && !g.own) continue;
    out.push([g.name, [...g.pages.map((n) => all.get(n)).filter(Boolean), ...(usual ? usual[1].filter((p) => !placed.has(p[0])) : [])], Boolean(g.own)]);
  }
  for (const [name, pages] of nav) if (!layout.menu.some((g) => g.name === name)) { const left = pages.filter((p) => !placed.has(p[0])); if (left.length) out.push([name, left, false]); }
  return out.filter(([, pages, own]) => pages.length || own && mode.on);
}
const asMenu = (now) => now.map(([name, pages, own]) => ({ name, own: Boolean(own), pages: pages.map((p) => p[0]) }));
function putMenu(now) { layout.menu = asMenu(now); save(); redrawMenu(); }
export function movePage(now, name, by) {
  const from = now.findIndex(([, pages]) => pages.some((p) => p[0] === name)), list = now[from][1], n = list.findIndex((p) => p[0] === name), it = list[n], next = now.map(([g, pages, own]) => [g, [...pages], own]);
  next[from][1].splice(n, 1);
  if (n + by >= 0 && n + by < list.length) next[from][1].splice(n + by, 0, it);
  else if (next[from + by]) next[from + by][1].splice(by < 0 ? next[from + by][1].length : 0, 0, it); else return;
  putMenu(next);
}
export function moveGroup(now, name, by) { const n = now.findIndex(([g]) => g === name), next = [...now]; if (!next[n + by]) return; [next[n], next[n + by]] = [next[n + by], next[n]]; putMenu(next); }
/** what: {page} or {group}; to: the name of a group, before: a page in it, "" = at its end. */
export function dropMenu(now, what, to, before = "") {
  const next = now.map(([g, pages, own]) => [g, [...pages], own]);
  if (what.group) { if (what.group === to) return; const n = next.findIndex(([g]) => g === what.group), [it] = next.splice(n, 1); next.splice(next.findIndex(([g]) => g === to), 0, it); return putMenu(next); }
  const from = next.find(([, pages]) => pages.some((p) => p[0] === what.page)), it = from[1].find((p) => p[0] === what.page), g = next.find(([n]) => n === to);
  if (before === what.page) return;
  from[1] = from[1].filter((p) => p !== it); const n = before ? g[1].findIndex((p) => p[0] === before) : g[1].length; g[1].splice(n, 0, it);
  putMenu(next);
}
let usualMenu = () => [];
export const setMenu = (fn) => { usualMenu = fn; };
async function newGroup() {
  const name = (await askText("Name of the new group", ""))?.trim(), now = menu(usualMenu());
  if (!name || now.some(([g]) => g === name)) return;
  putMenu([...now, [name, [], true]]);
}
export const dropGroup = (now, name) => { const g = now.find(([n]) => n === name); layout.menu = asMenu(now).filter((x) => x.name !== name).map((x) => ({ ...x, pages: x.pages.filter((p) => !g[1].some((q) => q[0] === p)) })); save(); redrawMenu(); };
