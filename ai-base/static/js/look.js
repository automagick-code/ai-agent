// His own colors, fonts and sizes (Settings > Appearance). ONE list: a new entry is one line in LOOK, the name of a CSS variable from the top of style.css. Saved in settings.json under "look", only what differs from the usual.
import { api, h } from "./api.js";

const FONTS = ["Inter", "Segoe UI", "Arial", "Verdana", "Tahoma", "Calibri", "Trebuchet MS", "Georgia", "Cambria", "Times New Roman", "Comic Sans MS", "Bahnschrift"], CODE = ["Consolas", "Cascadia Mono", "Cascadia Code", "Courier New", "Lucida Console", "JetBrains Mono", "Fira Code"];
export const LOOK = [
  ["--accent", "Accent", "color"], ["--bg", "Background", "color"], ["--side", "Bars left and right", "color"], ["--panel", "Boxes", "color"], ["--panel2", "Second gray, behind buttons", "color"], ["--line", "Lines", "color"],
  ["--text", "Text", "color"], ["--muted", "Gray text", "color"], ["--code-bg", "Behind code", "color"],
  ["--font", "Font of the app", "font", FONTS], ["--font-chat", "Font of the chat", "font", FONTS], ["--font-code", "Font of code", "font", CODE],
  ["--fs-base", "Size of the app", "size", 9, 20], ["--fs-chat", "Size of the chat", "size", 9, 24], ["--fs-code", "Size of code", "size", 8, 20],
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

const hex = (v) => (/^#[0-9a-f]{3}$/i.test(v) ? "#" + [...v.slice(1)].map((c) => c + c).join("") : v);
function control([id, label, kind, a, b]) {
  const v = now[id] || usual[id];
  if (kind === "color") return h("input", { type: "color", value: hex(v), "aria-label": label, oninput: (e) => set(id, e.target.value) });
  if (kind === "size") return h("input", { type: "number", min: a, max: b, step: .5, value: parseFloat(v), "aria-label": label, onchange: (e) => { const n = Math.min(b, Math.max(a, Number(e.target.value) || parseFloat(usual[id]))); e.target.value = n; set(id, `${n}px`); } });
  const list = "fonts" + id;
  return h("span", {}, h("input", { type: "text", list, value: now[id] || "", placeholder: "usual", "aria-label": label, onchange: (e) => set(id, e.target.value.replace(/["';{}<>\\]/g, "").trim()) }), h("datalist", { id: list }, a.map((f) => h("option", { value: f }))));
}

/** Settings > Appearance. */
export function panel(box) {
  first();
  const draw = () => box.replaceChildren(h("div", { class: "look-grid" }, LOOK.map((x) => h("label", { class: "look-row" }, h("span", {}, x[1]), control(x)))),
    h("label", { class: "look-row" }, h("span", {}, "Smoother letters"), h("input", { type: "checkbox", checked: now.smooth === true, onchange: (e) => set("smooth", e.target.checked) })),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => { apply({}); api("/api/appearance", { look: {} }).catch(() => {}); draw(); } }, "Back to the usual look"),
      h("span", { class: "muted small" }, "A font: choose one or type the name of any font on this PC.")));
  draw();
}
