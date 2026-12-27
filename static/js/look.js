// His own colors, fonts and sizes (Settings > Appearance). ONE list: a new entry is one line in LOOK, the name of a CSS variable from the top of style.css. Saved in settings.json under "look", only what differs from the usual.
import { api, h } from "./api.js";
import * as arrange from "./arrange.js";

const FONTS = ["Inter", "Segoe UI", "Arial", "Verdana", "Tahoma", "Calibri", "Trebuchet MS", "Georgia", "Cambria", "Times New Roman", "Comic Sans MS", "Bahnschrift"], CODE = ["Consolas", "Cascadia Mono", "Cascadia Code", "Courier New", "Lucida Console", "JetBrains Mono", "Fira Code"];
export const LOOK = [
  ["--accent", "Accent", "color"], ["--bg", "Background", "color"], ["--side", "Side bars", "color"], ["--panel", "Boxes", "color"], ["--panel2", "Behind buttons", "color"], ["--line", "Lines", "color"],
  ["--text", "Text", "color"], ["--muted", "Gray text", "color"], ["--code-bg", "Behind code", "color"],
  ["--font", "App font", "font", FONTS], ["--font-chat", "Chat font", "font", FONTS], ["--font-code", "Code font", "font", CODE],
  ["--fs-base", "App text size", "size", 9, 20], ["--fs-chat", "Chat text size", "size", 9, 24], ["--fs-code", "Code text size", "size", 8, 20],
];
const root = document.documentElement, KEY = "look";
let now = {}, usual = null;

/** The values of style.css, read before anything of his is put over them. */
function first() {
  if (usual) return usual;
  for (const [id] of LOOK) root.style.removeProperty(id);
  const css = getComputedStyle(root);
  return (usual = Object.fromEntries(LOOK.map(([id]) => [id, css.getPropertyValue(id).trim()])));
}

/** Dark or light writing on the accent, whichever can be read. */
function ink(color) { const n = parseInt(color.slice(1), 16), v = ((n >> 16) * .299 + ((n >> 8) & 255) * .587 + (n & 255) * .114); return v > 120 ? "#0b1210" : "#ffffff"; }

export function apply(look) {
  first();
  now = look && typeof look === "object" ? look : {};
  for (const [id, , kind] of LOOK) {
    const v = now[id];
    if (!v) root.style.removeProperty(id); else root.style.setProperty(id, kind === "font" ? `"${v}"` : v);
  }
  if (now["--accent"]) root.style.setProperty("--accent-ink", ink(now["--accent"])); else root.style.removeProperty("--accent-ink");
  root.classList.toggle("smooth", now.smooth === true);
  try { localStorage.setItem(KEY, JSON.stringify(now)); } catch { /* it comes from the app a moment later */ }
}

/** At the start: what was there last time at once, then what the app has saved. */
export async function start(settings) {
  try { apply(JSON.parse(localStorage.getItem(KEY) || "{}")); } catch { /* the usual look */ }
  apply((await settings).settings.look);
}

let timer = null;
function set(id, value) {
  const look = { ...now };
  if (value === "" || value === false || value === usual[id]) delete look[id]; else look[id] = value;
  apply(look);
  clearTimeout(timer);
  timer = setTimeout(() => api("/api/appearance", { look }).catch(() => {}), 400);
}

// ---------- a color: three sliders and the number; "Done", Esc or a click beside it closes (the one of the browser could not be closed, 12-26 22:53) ----------
const toHsl = (c) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255), max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min; if (!d) return [0, 0, l * 100]; const s = d / (1 - Math.abs(2 * l - 1)), n = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4; return [n * 60, s * 100, l * 100]; };
const toHex = (H, s, l) => { const a = (s / 100) * Math.min(l / 100, 1 - l / 100), f = (n) => { const k = (n + H / 30) % 12; return Math.round(255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, "0"); }; return `#${f(0)}${f(8)}${f(4)}`; };
let shut = null;
function swatch(id, label, color) {
  const button = h("button", { type: "button", class: "swatch", style: `background:${color}`, "aria-label": `${label}: change the color`, onclick: (e) => { e.preventDefault(); const mine = button.dataset.open; shut?.(); if (!mine) open(); } });
  function open() {
    const before = now[id] || "";
    let [H, s, l] = toHsl(color);
    const show = h("div", { class: "show" }), number = h("input", { type: "text", "aria-label": "Number of the color", style: "width:90px" });
    const paint = (c) => { color = c; show.style.background = button.style.background = c; number.value = c; set(id, c); };
    const slide = (text, max, value, put) => h("label", { class: "small" }, text, h("input", { type: "range", min: 0, max, value, oninput: (e) => { put(Number(e.target.value)); paint(toHex(H, s, l)); } }));
    const box = h("div", { class: "color-box", role: "dialog", "aria-label": label }, show, slide("Color", 360, H, (v) => { H = v; }), slide("Strength", 100, s, (v) => { s = v; }), slide("Light", 100, l, (v) => { l = v; }),
      h("div", { class: "row wrap" }, number, h("button", { type: "button", class: "btn small primary", onclick: () => shut() }, "Done"), h("button", { type: "button", class: "btn small", onclick: () => { set(id, before); color = hex(before || usual[id]); button.style.background = color; shut(); } }, "As it was")));
    number.onchange = () => { if (/^#[0-9a-f]{6}$/i.test(number.value.trim())) { [H, s, l] = toHsl(number.value.trim()); paint(number.value.trim()); } };
    const out = (e) => { if (e.type === "keydown" ? e.key === "Escape" : !box.contains(e.target) && e.target !== button) shut(); };
    shut = () => { box.remove(); delete button.dataset.open; document.removeEventListener("mousedown", out); document.removeEventListener("keydown", out); shut = null; };
    const r = button.getBoundingClientRect(), zoom = Number(getComputedStyle(document.documentElement).zoom) || 1;
    box.style.left = `${Math.max(8, r.right / zoom - 230)}px`; box.style.top = `${Math.min(r.bottom / zoom + 6, innerHeight / zoom - 230)}px`;
    show.style.background = color; number.value = color; button.dataset.open = "1";
    document.body.append(box); document.addEventListener("mousedown", out); document.addEventListener("keydown", out);
  }
  return button;
}

const hex = (v) => (/^#[0-9a-f]{3}$/i.test(v) ? "#" + [...v.slice(1)].map((c) => c + c).join("") : v);
function control([id, label, kind, a, b]) {
  const v = now[id] || usual[id];
  if (kind === "color") return swatch(id, label, hex(v));
  if (kind === "size") return h("input", { type: "number", min: a, max: b, step: .5, value: parseFloat(v), "aria-label": label, onchange: (e) => { const n = Math.min(b, Math.max(a, Number(e.target.value) || parseFloat(usual[id]))); e.target.value = n; set(id, `${n}px`); } });
  const list = "fonts" + id;
  return h("span", {}, h("input", { type: "text", list, value: now[id] || "", placeholder: "usual", "aria-label": label, onchange: (e) => set(id, e.target.value.replace(/["';{}<>\\]/g, "").trim()) }), h("datalist", { id: list }, a.map((f) => h("option", { value: f }))));
}

/** Settings > Appearance. */
export function panel(box) {
  first();
  const line = (name, el) => h("label", { class: "perm-row look-line" }, h("span", { class: "perm-text" }, h("b", {}, name)), el), part = (title, kinds, ...more) => [h("h1", {}, title), h("div", { class: "perm-card" }, LOOK.filter((x) => kinds.includes(x[2])).map((x) => line(x[1], control(x))), more)];
  const draw = () => box.replaceChildren(h("h1", {}, "Order"), h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Arrange"), h("div", { class: "muted small" }, "Move rows, headings, pages and groups, and make headings of your own. A bar at the bottom stays while it is on.")), h("input", { type: "checkbox", class: "switch", role: "switch", "aria-label": "Arrange", checked: arrange.mode.on, onchange: (e) => arrange.turn(e.target.checked) }))),
    ...part("Colors", ["color"]), ...part("Fonts", ["font"]), ...part("Text size", ["size"], line("Smoother letters", h("input", { type: "checkbox", class: "switch", role: "switch", checked: now.smooth === true, onchange: (e) => set("smooth", e.target.checked) }))),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => { apply({}); api("/api/appearance", { look: {} }).catch(() => {}); draw(); } }, "Defaults"),
      h("span", { class: "muted small" }, "A font: choose one or type the name of any font on this PC.")));
  draw();
}
