// ARRANGE, part 3: what he sees while he arranges: one handle at each thing (drag it, or click it for its small menu), "New section" between two sections, and the bar on top.
import { h } from "./api.js";
import { ask, askText } from "./dialog.js";
import * as parts from "./arrange_parts.js";
import * as order from "./arrange_order.js";
import { mode, save, saveNow } from "./arrange_menu.js";
import { apply, change, file, merged, mine, model, onPage, reset, turn } from "./arrange.js";

let shut = null, held = null;
/** A small menu at a button: [[label, what it does, or a list of the same]]. */
export function pop(button, list) {
  const again = button.dataset.open;
  shut?.();
  if (again) return;
  const box = h("div", { class: "arr-pop", role: "menu", "aria-label": button.getAttribute("aria-label") });
  const fill = (lines) => { box.replaceChildren(...lines.map(([label, does]) => h("button", { type: "button", role: "menuitem", class: "link", onclick: (e) => { e.stopPropagation(); if (Array.isArray(does)) return fill(does); shut?.(); does(); } }, label, Array.isArray(does) ? "\u2026" : ""))); place(); box.querySelector("button")?.focus({ preventScroll: true }); };
  const place = () => { if (!button.isConnected) return void shut?.(); const zoom = Number(getComputedStyle(document.body).zoom) || 1, r = button.getBoundingClientRect(), W = innerWidth / zoom, H = innerHeight / zoom; box.style.left = `${Math.max(8, Math.min(r.left / zoom, W - box.offsetWidth - 8))}px`; box.style.top = `${Math.max(8, Math.min(r.bottom / zoom + 4, H - box.offsetHeight - 8))}px`; };
  const away = (e) => { if (!box.contains(e.target) && !button.contains(e.target)) shut?.(); };
  const key = (e) => { const all = [...box.children], by = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (by) { e.preventDefault(); all[(all.indexOf(document.activeElement) + by + all.length) % all.length]?.focus(); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); shut?.(); button.focus(); } };
  shut = () => { shut = null; delete button.dataset.open; box.remove(); document.removeEventListener("mousedown", away, true); document.removeEventListener("keydown", key, true); document.removeEventListener("scroll", place, true); };
  button.dataset.open = "1"; document.body.append(box); fill(list);
  document.addEventListener("mousedown", away, true); document.addEventListener("keydown", key, true); document.addEventListener("scroll", place, true);
}
/** The handle. choices() is asked when he clicks. */
export const grip = (name, choices, what = "arr") => h("button", { type: "button", class: `${what} arr-grip`, title: "Drag it, or click for more", "aria-label": `Arrange: ${name}`, "aria-haspopup": "menu", onclick: (e) => { e.preventDefault(); e.stopPropagation(); pop(e.currentTarget, choices()); } }, "\u2807");

const shown = (key) => mine(false)?.names?.[key] || key.replace(/^#/, "") || "Top of the page";
async function rename(key) {
  const to = await askText("New name. Empty: the name it came with.", shown(key));
  if (to === null || to === undefined) return;
  const p = mine(), name = to.trim(), own = key.startsWith("#") && p.own.includes(key.slice(1));
  if (own) {
    const was = key.slice(1);
    if (!name || name === was) return;
    if (parts.sections().some((s) => s.name === name)) return void ask("There is a section with this name on this page.", "OK");
    parts.home();
    const swap = (o = {}) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k === was ? name : k === `#${was}` ? `#${name}` : k, v === was ? name : v]));
    Object.assign(p, { own: p.own.map((n) => (n === was ? name : n)), order: p.order.map((n) => (n === was ? name : n)), rows: swap(p.rows), joined: swap(p.joined), folds: swap(p.folds) });
  } else { parts.home(); p.names ||= {}; if (name && name !== key.replace(/^#/, "")) p.names[key] = name; else delete p.names[key]; }
  save(); apply();
}
const fold = (key) => { const p = mine(); p.folds ||= {}; if (key in p.folds) return [["Always open", () => { delete p.folds[key]; save(); apply(); }]]; return [["Fold", () => { p.folds[key] = false; save(); apply(); }]]; };
/** Its rows go back to where the app puts them. */
function removeOwn(name) { const p = mine(); parts.home(); p.own = p.own.filter((n) => n !== name); p.order = p.order.filter((n) => n !== name); delete p.rows[name]; for (const o of [p.joined, p.folds]) for (const k of Object.keys(o || {})) if (k === name || k === `#${name}` || o[k] === name) delete o[k]; save(); apply(); }
async function newSection(at) {
  const name = (await askText("Name of the new section", ""))?.trim();
  if (!name) return;
  if (parts.sections().some((s) => s.name === name)) return void ask("There is a section with this name on this page.", "OK");
  change((m, p) => { p.own.push(name); m.splice(at, 0, { name, groups: [] }); });
}

const wholes = () => { const set = new Set(merged().flatMap(parts.items).filter((x) => x.whole).map((x) => x.name)); return (n) => set.has(n); };
function ofHead(s, all, n) {
  const p = mine(false), key = `#${s.name}`, move = (by) => change((m) => { const k = m.findIndex((x) => x.name === s.name), o = m[k + by]; if (!o || !o.name) return false; [m[k], m[k + by]] = [o, m[k]]; }), up = all[n - 1];
  return [...(up?.name ? [["Move up", () => move(-1)]] : []), ...(all[n + 1] ? [["Move down", () => move(1)]] : []), ...fold(key),
    ...(up?.name ? [[`Join with "${shown(`#${up.name}`)}"`, () => change((m, q) => { const k = m.findIndex((x) => x.name === s.name); q.joined ||= {}; for (const x of [s.name, ...s.with]) q.joined[x] = up.name; m[k - 1].groups.push(...m[k].groups); q.rows = Object.fromEntries(Object.entries(q.rows).filter(([x]) => x !== s.name)); m.splice(k, 1); })]] : []),
    ...s.with.map((name) => [`Take "${shown(`#${name}`)}" out again`, () => { const q = mine(); parts.home(); delete q.joined[name]; const own = new Set(parts.sections().filter((x) => x.name === name).flatMap(parts.items).map((x) => x.name)); q.rows[s.name] = (q.rows[s.name] || []).filter((x) => !own.has(x)); save(); apply(); }]),
    ["Rename", () => rename(key)], ...(p?.own.includes(s.name) ? [["Remove, its rows go back", () => removeOwn(s.name)]] : [])];
}
function ofItem(x, s, all) {
  const whole = wholes(), m = model(), kids = mine(false)?.kids || {}, host = order.above(m, x.name, kids, whole), go = (by) => change((now, p) => order.step(now, x.name, by, p.kids, whole));
  return [["Move up", () => go(-1)], ["Move down", () => go(1)],
    ...(all.length > 1 ? [["Move to", all.filter((o) => o.name !== s.name).map((o) => [shown(`#${o.name}`), () => change((now, p) => { delete p.kids[x.name]; order.under(now, x.name, o.name, p.kids, whole); })])]] : []),
    ...(kids[x.name] ? [[`Take out of "${shown(kids[x.name])}"`, () => change((now, p) => order.out(now, x.name, p.kids))]] : host ? [[`Put inside "${shown(host)}"`, () => change((_, p) => { p.kids[x.name] = host; })]] : []),
    ...(Object.values(kids).includes(x.name) ? fold(x.name) : []), ["Rename", () => rename(x.name)]];
}

export function handles() {
  const all = merged(), seen = new Set();
  const add = (n) => h("button", { type: "button", class: "arr-add", onclick: () => newSection(n) }, "New section");
  all.forEach((s, n) => {
    if (s.head && !s.head.matches(".arr-hide")) { parts.headLine(s.head).prepend(grip(shown(`#${s.name}`), () => ofHead(s, all, n))); drag(s.head, { head: s.name }); drop(s.head, s, null); s.head.before(add(n)); }
    for (const x of parts.items(s)) {
      if (seen.has(x.name)) continue;
      seen.add(x.name);
      (x.whole ? parts.nameSpot(x.el, true) : parts.rowLine(x.el)).prepend(grip(shown(x.name), () => ofItem(x, s, all)));
      drag(x.el, { item: x.name }); drop(x.el, s, x);
    }
    for (const c of s.els) if (c.matches(".own-card")) drop(c, s, null);
  });
  parts.root().append(add(all.length));
}
function drag(el, what) {
  el.draggable = true;
  el.ondragstart = (e) => { if (!mode.on || e.target.matches?.("input, textarea, select")) return; e.stopPropagation(); shut?.(); held = what; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", ""); el.classList.add("arr-moves"); };
  el.ondragend = () => { held = null; el.classList.remove("arr-moves"); clear(); };
}
const clear = (but) => document.querySelectorAll(".arr-over, .arr-under").forEach((x) => x !== but && x.classList.remove("arr-over", "arr-under"));
function drop(el, s, x) {
  const fits = () => mode.on && held && (held.head !== undefined ? held.head !== s.name : held.item !== x?.name), low = (e) => { const r = el.getBoundingClientRect(); return e.clientY > r.top + r.height / 2; };
  el.ondragover = (e) => { if (!fits()) return; e.preventDefault(); e.stopPropagation(); const below = low(e); clear(el); el.classList.toggle("arr-under", below); el.classList.toggle("arr-over", !below); };
  el.ondrop = (e) => {
    if (!fits()) return;
    e.preventDefault(); e.stopPropagation();
    const below = low(e), what = held, whole = wholes();
    clear(); held = null;
    change((m, p) => {
      if (what.head !== undefined) { const [it] = m.splice(m.findIndex((o) => o.name === what.head), 1), at = m.findIndex((o) => o.name === s.name); m.splice(x || !s.name ? at + 1 : at, 0, it); return; }
      const host = x && (p.kids[x.name] || ""), into = host && host !== what.item && !order.family(order.find(m, what.item).group, order.find(m, what.item).n, p.kids)[1];
      if (!x) { delete p.kids[what.item]; return order.under(m, what.item, s.name, p.kids, whole, true); }
      if (order.beside(m, what.item, x.name, below, p.kids, whole) === false) return false;
      if (into && !whole(what.item)) p.kids[what.item] = host; else delete p.kids[what.item];      // dropped between rows that lie inside another: it lies there too
    });
  };
}

/** On top of the page, where it covers nothing. */
export function bar() {
  let el = document.getElementById("arrangeBar");
  shut?.();
  if (!mode.on || !onPage()) return void el?.remove();
  if (!el) { el = h("div", { id: "arrangeBar", class: "arrange-bar", role: "status" }); document.getElementById("pageTitle").before(el); }
  const small = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label), back = (what, text) => async () => { if (await ask(text)) reset(what); };
  const said = h("span", { class: "grow" }, parts.root() ? "Drag things by their dots, or click the dots for more." : "This page stays as it is. The menu at the left can be arranged.");
  el.replaceChildren(said, small("Reset", (e) => pop(e.currentTarget, [["This page", back("page", "Put this page back to how the app comes?")], ["The menu", back("menu", "Put the menu back to how the app comes?")], ["Everything", back("all", "Put all pages and the menu back to how the app comes?")]])),
    small("Save my order", async () => { await saveNow(); try { said.textContent = `Saved: ${(await file()).path}`; } catch (e) { said.textContent = e.message; } }), small("Done", () => turn(false), "primary"));
}
