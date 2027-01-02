// His own colors, fonts and sizes (Settings > Appearance). ONE list: a new entry is one line in LOOK, the name of a CSS variable from the top of style.css. Saved in settings.json under "look", only what differs from the usual.
import * as live from "./live_open.js";
import { info, pills, row, toggle } from "./opts.js";
import { api, h } from "./api.js";
import * as arrange from "./arrange.js";
import * as fonts from "./fonts.js";
import { pick } from "./look_pick.js";

export const LOOK = [
  ["--accent", "Accent", "color"], ["--bg", "Background", "color"], ["--side", "Side bars", "color"], ["--panel", "Boxes", "color"], ["--panel2", "Behind buttons", "color"], ["--line", "Lines", "color"],
  ["--text", "Text", "color"], ["--muted", "Gray text", "color"], ["--code-bg", "Behind code", "color"],
  ["--font", "App font", "font"], ["--font-chat", "Chat font", "font"], ["--font-code", "Code font", "font"],
  ["--fs-base", "App size", "size", 9, 20], ["--fs-chat", "Chat size", "size", 9, 24], ["--fs-code", "Code size", "size", 8, 20],
  ["--fs-page", "Page titles", "size", 10, 48], ["--fs-head", "Headings", "size", 9, 36], ["--fs-side", "Menu size", "size", 8, 20],
];
const WHAT = { color: (n) => `The color of: ${n}. Click it to choose another one.`, font: (n) => `The letters of: ${n}. The list shows each font as it looks.`, size: (n) => `How big it is: ${n}. Choose from the list or type a number.` };
const WHAT = { color: (n) => `The color of: ${n}. Click it to choose another one.`, font: (n) => `The letters of: ${n}. The list shows each font as it looks.`, size: (n) => `How big it is: ${n}. Choose from the list or type a number.` };
const WHAT = { color: (n) => `The color of: ${n}. Click it to choose another one.`, font: (n) => `The letters of: ${n}. The list shows each font as it looks.`, size: (n) => `How big it is: ${n}. Choose from the list or type a number.` };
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
  root.classList.toggle("own-side", !!now["--fs-side"]);   // the side menu has two sizes; only with one of his own both follow it (look.css)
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
    const r = button.getBoundingClientRect(), zoom = Number(getComputedStyle(document.body).zoom) || 1;
    box.style.left = `${Math.max(8, r.right / zoom - 230)}px`; box.style.top = `${Math.min(r.bottom / zoom + 6, innerHeight / zoom - 230)}px`;
    show.style.background = color; number.value = color; button.dataset.open = "1";
    document.body.append(box); document.addEventListener("mousedown", out); document.addEventListener("keydown", out);
  }
  return button;
}

const hex = (v) => (/^#[0-9a-f]{3}$/i.test(v) ? "#" + [...v.slice(1)].map((c) => c + c).join("") : v);
const buttons = [];
const put = (id, v) => { set(id, v); for (const b of buttons) b.fresh(); };   // the size of titles goes with the app text size, a sample goes with its font

/** The font that is really seen: the first of the row that is on this PC. */
function real(id) {
  const row = id === "--font-code" ? [now[id], "Consolas", "Cascadia Mono"] : id === "--font-chat" ? [now[id], usual[id], now["--font"], usual["--font"], "Segoe UI"] : [now[id], usual[id], "Segoe UI"];
  return row.find((n) => n && fonts.there(n)) || "from Windows";
}
const own = (id) => { const mine = now[id]; delete now[id]; const name = real(id); if (mine) now[id] = mine; return `Usual (${name})`; };
const FAMILY = { "--font-code": 'var(--font-code), Consolas, "Cascadia Mono", monospace', "--font-chat": 'var(--font-chat), var(--font), "Segoe UI", system-ui, sans-serif', "--font": 'var(--font), "Segoe UI", system-ui, sans-serif' };
const inFont = (name) => (fonts.readable(name) ? `font-family:"${name}", "Segoe UI", system-ui, sans-serif` : "");
const usualFont = (id) => { const mine = now[id], name = own(id).slice(7, -1); return mine || !name.startsWith("from Windows") ? inFont(name) : `font-family:${FAMILY[id]}`; };

function fontControl(id, label) {
  return pick({ label, value: () => now[id] || "", onPick: (v) => put(id, v),
    shown: () => (now[id] ? { text: now[id] + (fonts.there(now[id]) ? "" : " (not on this PC)"), style: inFont(now[id]) } : { text: own(id), style: usualFont(id) }),
    items: () => { const list = fonts.names(id === "--font-code"); if (now[id] && !list.includes(now[id])) list.unshift(now[id]); return [{ value: "", text: own(id), style: usualFont(id) }, ...list.map((n) => ({ value: n, text: n, style: inFont(n), note: fonts.there(n) ? "" : "not on this PC" }))]; },
    typed: { hint: "Find or type a font", filter: true, take: (text, left) => { const name = text.replace(/[^\p{L}\p{N}_ .-]/gu, "").trim().slice(0, 60); return !name ? null : left.find((x) => x.value.toLowerCase() === name.toLowerCase())?.value ?? (fonts.there(name) ? name : left[0]?.value ?? name); } },
    more: () => (fonts.canAsk() ? { text: "Show all fonts on this PC", run: fonts.askAll } : null),
    opened: async () => (await fonts.allowed()) && (await fonts.askAll(), true) });
}

/** The usual size in px. Titles are a sum with the app text size, so it is worked out on a real element. */
function usualSize(id) {
  const probe = h("i", { style: `position:absolute;visibility:hidden;width:calc(100 * var(${id}))` });
  root.style.removeProperty(id); root.append(probe);
  const px = parseFloat(getComputedStyle(probe).width) / 100;
  probe.remove(); if (now[id]) root.style.setProperty(id, now[id]);
  return Math.round(px * 10) / 10;
}
const SAMPLE = { "--fs-chat": ["How is the weather?", "--font-chat"], "--fs-code": ["let a = 10;", "--font-code"], "--fs-page": ["Page title", "--font", 650], "--fs-head": ["Heading", "--font", 650], "--fs-side": ["Chats", "--font"] };
function sizeControl(id, label, least, most) {
  const [words, font, bold] = SAMPLE[id] || ["The quick brown fox", "--font"], size = () => parseFloat(now[id]) || 0;
  const style = (n) => `font-family:${FAMILY[font]};font-size:${n}px;font-weight:${bold || 400}`;
  const steps = () => { const list = []; for (let n = least; n <= most; n += n < 14 ? .5 : n < 24 ? 1 : 2) list.push(n); if (size() && !list.includes(size())) list.push(size()); return list.sort((a, b) => a - b); };
  return pick({ label, value: () => size() || "", onPick: (v) => put(id, v ? `${v}px` : ""),
    shown: () => ({ text: size() ? String(size()) : `Usual (${usualSize(id)})`, style: `font-family:${FAMILY[font]}` }),
    items: () => [{ value: "", text: `Usual (${usualSize(id)})`, style: style(usualSize(id)) }, ...steps().map((n) => ({ value: n, text: `${n}  ${words}`, style: style(n) }))],
    typed: { hint: `Or type a size, ${least} to ${most}`, take: (text) => { const n = parseFloat(text.replace(",", ".")); return n ? Math.min(most, Math.max(least, Math.round(n * 10) / 10)) : null; } } });
}

function control([id, label, kind, a, b]) {
  if (kind === "color") return swatch(id, label, hex(now[id] || usual[id]));
  const button = kind === "size" ? sizeControl(id, label, a, b) : fontControl(id, label);
  buttons.push(button);
  return button;
}

/** Settings > Appearance. */
export function panel(box) {
  first();
  const line = (name, el, help) => h("label", { class: "perm-row look-line" }, h("span", { class: "perm-text" }, h("b", {}, name), info(help)), el), part = (title, kinds, ...more) => [h("h1", {}, title), h("div", { class: "perm-card" }, LOOK.filter((x) => kinds.includes(x[2])).map((x) => line(x[1], control(x), WHAT[x[2]](x[1].toLowerCase()))), more)];
  const draw = () => { buttons.length = 0; box.replaceChildren(h("h1", {}, "Order"), h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Arrange"), info("Move rows, headings, pages and groups, and make headings of your own. A bar at the bottom stays while it is on.")), h("input", { type: "checkbox", class: "switch", role: "switch", "aria-label": "Arrange", checked: arrange.mode.on, onchange: (e) => arrange.turn(e.target.checked) })),
      row("Thinking", "In the chat: how long the model's thinking stays open by itself. Closed: a click opens it. While it thinks: it shuts when the answer begins. Until off screen: you can read it in peace, it shuts when you have scrolled a whole screen past it. Always: also in old chats. What you open or shut yourself stays that way.", pills(live.CHOICES, live.choice(), live.choose, "Thinking")),
      row("Tool steps", "The lines with a wrench: a search, a file, a command. On: what comes back from one is open while it is the newest. Off: a click opens it.", toggle(live.tools(), live.chooseTools, "Tool steps")),
      h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Code button"), info("A button beside the message box. It puts what you marked between code signs. Ctrl+E does the same without the button.")), h("input", { type: "checkbox", class: "switch", role: "switch", "aria-label": "Code button", checked: !document.getElementById("codeBtn").classList.contains("hidden"), onchange: (e) => { document.getElementById("codeBtn").classList.toggle("hidden", !e.target.checked); try { localStorage.setItem("codeButton", e.target.checked ? "yes" : "no"); } catch { /* until the page is closed */ } } }))),
    ...part("Colors", ["color"]), ...part("Fonts", ["font"]), ...part("Text size", ["size"], line("Smooth text", h("input", { type: "checkbox", class: "switch", role: "switch", checked: now.smooth === true, onchange: (e) => set("smooth", e.target.checked) }), "Draws letters with softer edges. What looks better depends on your screen: try both.")),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => { apply({}); api("/api/appearance", { look: {} }).catch(() => {}); draw(); } }, "Defaults"),
      h("span", { class: "muted small" }, "\"Usual\" in a list takes back that one thing.")));};
  draw();
}
