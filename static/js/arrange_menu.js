// ARRANGE, part 4: the menu at the left in his order, and what is shared by all parts: the layout, whether he arranges now, saving.
import { api } from "./api.js";
import { askText } from "./dialog.js";

export const layout = { pages: {}, menu: [] };
export const mode = { on: false };
let timer = 0, draw = () => {}, usual = () => [];
export function save() { clearTimeout(timer); timer = setTimeout(saveNow, 300); }
export const saveNow = () => { clearTimeout(timer); return api("/api/appearance", { layout }).catch(() => {}); };
/** Draws the menu anew; the first call says how. */
export function redraw(fn) { if (fn) draw = fn; draw(); }
export const setMenu = (fn) => { usual = fn; };

/** NAV in his order: [[group, pages, own]]. A page the layout does not know stays in its own group. */
export function menu(nav) {
  if (!layout.menu.length) return nav;
  const all = new Map(nav.flatMap(([, pages]) => pages.map((p) => [p[0], p]))), placed = new Set(layout.menu.flatMap((g) => g.pages)), out = [];
  for (const g of layout.menu) {
    const app = nav.find(([n]) => n === g.name);
    if (!app && !g.own) continue;
    out.push([g.name, [...g.pages.map((n) => all.get(n)).filter(Boolean), ...(app ? app[1].filter((p) => !placed.has(p[0])) : [])], Boolean(g.own)]);
  }
  for (const [name, pages] of nav) if (!layout.menu.some((g) => g.name === name)) { const left = pages.filter((p) => !placed.has(p[0])); if (left.length) out.push([name, left, false]); }
  return out.filter(([, pages, own]) => pages.length || own && mode.on);
}
const asMenu = (now) => now.map(([name, pages, own]) => ({ name, own: Boolean(own), pages: pages.map((p) => p[0]) }));
const copy = (now) => now.map(([g, pages, own]) => [g, [...pages], own]);
function putMenu(now) { layout.menu = asMenu(now); save(); draw(); }

function movePage(now, name, by) {
  const next = copy(now), from = next.findIndex(([, pages]) => pages.some((p) => p[0] === name)), list = next[from][1], n = list.findIndex((p) => p[0] === name), [it] = list.splice(n, 1);
  if (n + by >= 0 && n + by <= list.length) list.splice(n + by, 0, it);
  else if (next[from + by]) next[from + by][1].splice(by < 0 ? next[from + by][1].length : 0, 0, it); else return;
  putMenu(next);
}
function moveGroup(now, name, by) { const n = now.findIndex(([g]) => g === name), next = [...now]; if (!next[n + by]) return; [next[n], next[n + by]] = [next[n + by], next[n]]; putMenu(next); }
/** what: {page} or {group}; to: the name of a group, before: a page in it, "" = at its end. */
export function dropMenu(now, what, to, before = "") {
  const next = copy(now);
  if (what.group) { if (what.group === to) return; const n = next.findIndex(([g]) => g === what.group), at = next.findIndex(([g]) => g === to), [it] = next.splice(n, 1); next.splice(at, 0, it); return putMenu(next); }
  if (before === what.page) return;
  const from = next.find(([, pages]) => pages.some((p) => p[0] === what.page)), it = from[1].find((p) => p[0] === what.page), g = next.find(([n]) => n === to);
  from[1] = from[1].filter((p) => p !== it); const n = before ? g[1].findIndex((p) => p[0] === before) : g[1].length; g[1].splice(n, 0, it);
  putMenu(next);
}
export async function newGroup() {
  const name = (await askText("Name of the new group", ""))?.trim(), now = menu(usual());
  if (name && !now.some(([g]) => g === name)) putMenu([...now, [name, [], true]]);
}
async function renameGroup(now, name) { const to = (await askText("New name", name))?.trim(); if (to && !now.some(([g]) => g === to)) putMenu(now.map(([g, pages, own]) => [g === name ? to : g, pages, own])); }
function dropGroup(now, name) { const g = now.find(([n]) => n === name); layout.menu = asMenu(now).filter((x) => x.name !== name).map((x) => ({ ...x, pages: x.pages.filter((p) => !g[1].some((q) => q[0] === p)) })); save(); draw(); }

/** What the handle of a page or a group offers: [[label, what it does, or a list]]. */
export function choices(now, what, own) {
  if (what.group) return [["Move up", () => moveGroup(now, what.group, -1)], ["Move down", () => moveGroup(now, what.group, 1)], ...(own ? [["Rename", () => renameGroup(now, what.group)], ["Remove, its pages go back", () => dropGroup(now, what.group)]] : [])];
  const at = now.find(([, pages]) => pages.some((p) => p[0] === what.page))?.[0];
  return [["Move up", () => movePage(now, what.page, -1)], ["Move down", () => movePage(now, what.page, 1)], ["Move to", now.filter(([g]) => g !== at).map(([g]) => [g, () => dropMenu(now, what, g)])]];
}
