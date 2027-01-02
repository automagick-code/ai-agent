// ARRANGE (his word 12-27 11:52, built anew after his words of 01-01 17:46): he moves things around himself, without any programming: rows and headings on a page, pages and groups in the menu, headings of his own. Kept in settings.json under "layout".
// Pages draw themselves as always; right after that this puts what is there into his order. What he never moved, and what a new version brings, stays where the app puts it, so nothing can get lost.
// layout = { pages: { "view/sub": { order: [headings], own: [headings of his], rows: see arrange_order.js, kids: {row: the row it lies in}, joined: {heading: the one it went into}, folds: {"row" or "#heading": open?}, names: {"row" or "#heading": his name} } }, menu: [{ name, own, pages: [names] }] }
// arrange_parts.js reads the page, arrange_order.js reckons, arrange_tools.js has the handles, arrange_menu.js the menu at the left.
import { api, h } from "./api.js";
import * as parts from "./arrange_parts.js";
import * as order from "./arrange_order.js";
import { layout, mode, save, redraw } from "./arrange_menu.js";
import { bar, handles } from "./arrange_tools.js";

export { layout, mode };
export * from "./arrange_menu.js";
let page = "", watching = false;

/** What he did to the page he is on; made when it is first needed. */
export const mine = (make = true) => { const p = layout.pages[page]; return p || (make ? (layout.pages[page] = { order: [], own: [], rows: {} }) : null); };
export const onPage = () => page;
const has = () => { const p = mine(false); return p && Boolean(p.order.length || p.own.length || Object.keys(p.rows).length || ["kids", "joined", "folds", "names"].some((k) => Object.keys(p[k] || {}).length)); };

export async function start(settings, menu) {
  const kept = (await settings).settings.layout;
  if (kept && typeof kept === "object") Object.assign(layout, { pages: kept.pages || {}, menu: Array.isArray(kept.menu) ? kept.menu.map((g) => ({ ...g, pages: (g.pages || []).map((n) => (n === "What it may do" ? "Permissions" : n)) })) : [] });      // its name until 0.20
  redraw(menu);
  apply();
}

/** The headings as he has them: one that he joined with another counts to that one. */
export function merged() {
  const joined = mine(false)?.joined || {}, out = [];
  for (const s of parts.sections()) { const host = joined[s.name] && out.find((x) => x.name === joined[s.name]); if (host) { host.els.push(...s.els.filter((x) => x !== s.head)); host.with.push(s.name); } else out.push({ ...s, els: [...s.els], with: [] }); }
  return out;
}
export const model = () => { const seen = new Set(), once = (n) => !seen.has(n) && seen.add(n); return merged().map((s) => ({ name: s.name, groups: parts.cells(s).map(({ card, whole }) => (whole ? [whole] : parts.rows(card).map(parts.rowName)).filter(once)).filter((g) => g.length) })); };
/** Changes his order and shows it. do_(model, his page) may say false: nothing changed. */
export function change(do_) {
  const p = mine(), m = model();
  p.kids ||= {};
  if (do_(m, p) === false) return;
  order.write(p, m);
  save(); apply();
}

function headings(p) {
  const root = parts.root(), here = new Set(parts.sections(root).map((s) => s.name));
  for (const name of p.own) if (!here.has(name)) root.append(h("div", { class: "page-head tools-head own-head" }, h("h1", {}, name)), h("div", { class: "perm-card own-card" }));
  const rest = () => parts.sections(root).filter((s) => s.head), now = rest().map((s) => s.name), joined = p.joined || {};
  let want = p.order.length ? order.sorted(now, (n) => n, p.order) : now;
  for (const [name, host] of Object.entries(joined)) if (want.includes(name) && want.includes(host)) { want = want.filter((n) => n !== name); let at = want.indexOf(host) + 1; while (joined[want[at]] === host) at++; want.splice(at, 0, name); }
  want.forEach((name, n) => {
    const all = rest(), s = all[n].name === name ? null : all.slice(n).find((x) => x.name === name);
    if (!s) return;
    const spot = n ? all[n - 1].els.at(-1) : all[0].els[0], box = spot.parentElement;
    let next = n ? spot.nextSibling : spot;
    for (const el of s.els) { parts.put(el, box, next, s.els); next = el.nextSibling; }
  });
}
function rowsOf(p, name, list) {
  const s = () => merged().find((x) => x.name === name), sec = s();
  if (!sec) return;
  const all = merged(), own = parts.items(sec), find = (n) => own.find((x) => x.name === n) || all.flatMap(parts.items).find((x) => x.name === n), used = new Set(), want = [];
  for (const group of order.read(list, parts.cells(sec).map(({ card, whole }) => (whole ? [whole] : parts.rows(card).map(parts.rowName))))) {
    const found = group.map(find).filter(Boolean);
    if (!found.length) continue;
    if (found[0].whole) { want.push(found[0].el); continue; }
    const cards = parts.cells(sec).filter((c) => !c.whole).map((c) => c.card), free = (c) => c && cards.includes(c) && !used.has(c);
    let card = found.map((x) => x.card).find(free) || cards.find((c) => free(c) && c.matches(".own-card, .arr-card"));
    if (!card) { card = h("div", { class: "perm-card arr-card" }); sec.els.at(-1).after(card); sec.els.push(card); }
    used.add(card); want.push(card);
    const rows = found.filter((x) => !x.whole).map((x) => x.el), now = parts.rows(card), full = order.sorted([...now, ...rows.filter((x) => !now.includes(x))], parts.rowName, group);
    full.forEach((el, n) => { const at = parts.rows(card); if (at[n] === el) return; const prev = at[n - 1]; prev ? parts.put(el, prev.parentElement, prev.nextSibling) : at[0] ? parts.put(el, at[0].parentElement, at[0]) : parts.put(el, card, card.firstChild); });
  }
  for (const el of want) if (!parts.cells(s()).some((c) => c.card === el)) { const last = s().els.at(-1); parts.put(el, last.parentElement, last.nextSibling); }
  const cells = () => parts.cells(s()).map((c) => c.card), full = order.sorted(cells(), (x) => want.indexOf(x), want.map((_, n) => n));
  full.forEach((el, n) => { const now = cells(); if (now[n] === el) return; n ? parts.put(el, now[n - 1].parentElement, now[n - 1].nextSibling) : parts.put(el, now[0].parentElement, now[0]); });
}
const hide = (el) => el.classList.add("arr-hide");
/** Names, what lies inside of what, what is folded, and what has become empty. */
function looks(p) {
  const kids = p.kids || {}, folds = p.folds || {}, names = p.names || {};
  for (const s of parts.sections()) if (s.head && p.joined?.[s.name] && parts.sections().some((x) => x.name === p.joined[s.name])) hide(s.head);
  const arrow = (key, spot, name) => { const open = folds[key]; spot.prepend(h("button", { type: "button", class: "link arr-fold", "aria-expanded": String(open), "aria-label": `${open ? "Fold" : "Open"}: ${name}`, onclick: (e) => { e.preventDefault(); e.stopPropagation(); folds[key] = !open; save(); apply(); } }, open ? "\u25be" : "\u25b8")); };
  for (const s of merged()) {
    const all = parts.items(s), body = s.els.filter((x) => x !== s.head);
    for (const x of all) if (names[x.name]) parts.call(parts.nameSpot(x.el, x.whole), names[x.name]);
    let host = "";
    for (const x of all) {
      if (x.whole || kids[x.name] !== host || !host) { host = x.whole || kids[x.name] ? "" : x.name; continue; }
      x.el.classList.add("arr-kid");
      if (folds[host] === false && !mode.on) hide(x.el);
    }
    for (const x of all) if (x.name in folds && all.some((y) => kids[y.name] === x.name)) arrow(x.name, parts.nameSpot(x.el, x.whole), x.name);
    for (const { card, whole } of parts.cells(s)) if (!whole && !card.matches(".own-card") && parts.blank(card)) hide(card);
    const own = p.own.includes(s.name), none = own && !all.length;
    for (const c of body.filter((x) => x.matches(".own-card"))) if (none && mode.on) c.append(h("div", { class: "muted small pad-y arr" }, "Drag rows in here.")); else if (!parts.rows(c).length) hide(c);
    if (!s.head) continue;
    if (own ? none && !mode.on : !all.length && p.rows[s.name] && body.every(parts.blank)) hide(s.head);
    if (names[`#${s.name}`]) parts.call(parts.headLine(s.head), names[`#${s.name}`]);
    if (`#${s.name}` in folds) { arrow(`#${s.name}`, parts.headLine(s.head), s.name); if (!folds[`#${s.name}`] && !mode.on) body.forEach(hide); }
  }
}

/** Before a page draws itself anew: some keep parts of the old page, and a row that lies elsewhere would be gone with it. */
export const home = () => parts.home();
/** After a page has drawn itself. */
export function apply() {
  if (!page || watching === "busy") return;
  watching = "busy"; eye.disconnect();
  try {
    document.querySelectorAll(".arr, .arr-fold, .arr-add").forEach((x) => x.remove());
    document.querySelectorAll(".arr-hide, .arr-kid").forEach((x) => x.classList.remove("arr-hide", "arr-kid"));
    document.querySelectorAll(".page [draggable=true]").forEach((x) => x.removeAttribute("draggable"));
    parts.settle();
    const p = mine(false);
    if (p && parts.root()) { headings(p); for (const [name, list] of Object.entries(p.rows)) if (list.length) rowsOf(p, name, list); looks(p); }
    if (mode.on && parts.root()) handles();
  } finally { watching = false; look(); }
}
const eye = new MutationObserver(() => apply());
function look() { if (mode.on || has()) document.querySelectorAll(".view .page").forEach((x) => eye.observe(x, { childList: true, subtree: true })); }

/** From the menu: he is on this page now. */
export function here(view, sub) { page = view === "chat" || view === "tools" && sub === "find" ? "" : `${view}/${sub || ""}`; bar(); setTimeout(apply); }
export function turn(on) { mode.on = on; document.body.classList.toggle("arranging", on); const box = document.querySelector("#lookBox [aria-label=Arrange]"); if (box) box.checked = on; bar(); redraw(); apply(); }
/** This page, or the menu, or all of it, as the app comes. */
export function reset(what) {
  if (what !== "menu") { parts.home(); if (what === "page") delete layout.pages[page]; else layout.pages = {}; }
  if (what !== "page") layout.menu = [];
  save(); redraw(); apply();
}
export const file = () => api("/api/appearance/order", {});
