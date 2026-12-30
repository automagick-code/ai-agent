// Words of the message box the listener was not sure of (core/doubts.py): a thin line under them. A click on one offers other choices, or he types it. What stays marked is told to the model with the message, so that it asks before something risky rests on such a word. Nothing here holds him up.
import { fit } from "./on_screen.js";
import { api, h, $ } from "./api.js";

let host = null, list = [], right = new Set(), glass = null, menu = null, changed = () => {};
const bare = (w) => w.replace(/\u2019/g, "'").replace(/^[^\p{L}\p{N}_]+|[^\p{L}\p{N}_]+$/gu, "").toLowerCase(), key = (d) => `${bare(d.word)}|${d.before}|${d.after}`;

export function init(page, onChange) {
  host = page; changed = onChange;
  const box = $("input");
  glass = h("div", { class: "doubt-glass", "aria-hidden": "true" });
  box.after(glass);
  box.addEventListener("input", draw);
  box.addEventListener("scroll", () => { glass.scrollTop = box.scrollTop; });
  box.addEventListener("click", () => { const at = box.selectionStart, hit = at === box.selectionEnd && places().find((p) => at >= p.from && at <= p.to); if (hit) open(hit); else close(); });
  new ResizeObserver(draw).observe(box);
  document.addEventListener("click", (e) => { if (menu && !menu.contains(e.target) && e.target !== box && !e.target.closest(".doubt-word")) close(); });
}

export function take(rows) { list = rows; draw(); }
export function clear() { list = []; right.clear(); close(); draw(); }

/** Where they stand now: the word, with one of its neighbors still beside it. He may have changed the text meanwhile. */
function places() {
  if (!list.length) return [];
  const words = [...host.box().matchAll(/\S+/g)].map((m) => ({ from: m.index, to: m.index + m[0].length, text: m[0], bare: bare(m[0]) })), used = new Set(), out = [];
  for (const d of list) {
    if (right.has(key(d))) continue;
    const n = words.findIndex((w, i) => !used.has(i) && w.bare === bare(d.word) && ((words[i - 1]?.bare || "") === d.before || (words[i + 1]?.bare || "") === d.after));
    if (n >= 0) { used.add(n); out.push({ ...words[n], d }); }
  }
  return out.sort((a, b) => a.from - b.from);
}

/** A sheet of glass over the box with the same letters, unseen, only the lines are drawn. */
function draw() {
  if (!glass) return;
  const box = $("input"), text = host.box(), marks = places(), out = [];
  let at = 0;
  for (const m of marks) { out.push(text.slice(at, m.from), h("u", {}, m.text)); at = m.to; }
  glass.replaceChildren(...(marks.length ? [...out, text.slice(at)] : []));
  if (marks.length) {
    const s = getComputedStyle(box);
    for (const k of ["font", "letterSpacing", "wordSpacing", "lineHeight", "padding", "textIndent"]) glass.style[k] = s[k];
    Object.assign(glass.style, { left: `${box.offsetLeft}px`, top: `${box.offsetTop}px`, width: `${box.clientWidth}px`, height: `${box.clientHeight}px` });
    glass.scrollTop = box.scrollTop;
  }
}

/** The same words as buttons for the line below the box. */
export const links = () => places().map((p) => h("button", { type: "button", class: "link small doubt-word", title: "Other choices, or type it", onclick: () => open(p) }, p.text.replace(/^[^\p{L}\p{N}_]+|[^\p{L}\p{N}_]+$/gu, "")));

function close() { menu?.remove(); menu = null; }

function open(p) {
  close();
  const word = p.text.replace(/^[^\p{L}\p{N}_]+|[^\p{L}\p{N}_]+$/gu, "");
  const put = (to) => {
    const now = places().find((x) => key(x.d) === key(p.d)) || p, text = host.box(), at = now.from + now.text.indexOf(word);
    close(); right.add(key(p.d));
    if (to && to !== word && text.slice(at, at + word.length) === word) { host.set(text.slice(0, at) + to + text.slice(at + word.length)); host.tell(`${word} is now ${to}. Say "learn the word ${to}", and it knows it next time.`); }
    draw(); changed();
  };
  const choice = (t) => h("button", { type: "button", class: "btn small", onclick: () => put(t) }, t), more = h("span", { class: "muted small" }, "Listening again\u2026");
  const own = h("input", { type: "text", "aria-label": `Instead of ${word}`, placeholder: "Or type it", onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); if (own.value.trim()) put(own.value.trim()); } if (e.key === "Escape") { close(); $("input").focus(); } } });
  menu = h("div", { class: "doubt-menu", role: "dialog", "aria-label": `Not sure of ${word}` }, h("div", {}, "Heard: ", h("b", {}, word)), h("div", { class: "row wrap" }, h("button", { type: "button", class: "btn small", onclick: () => put("") }, "That is right"), more), own);
  document.body.append(menu);
  const mark = [...glass.querySelectorAll("u")][places().findIndex((x) => key(x.d) === key(p.d))], at = (mark || $("input")).getBoundingClientRect();
  const zoom = Number(getComputedStyle(document.body).zoom) || 1;              // the size of the app: what is measured is bigger than what is set
  menu.style.left = `${Math.max(8, Math.min(at.left, innerWidth - menu.getBoundingClientRect().width - 8)) / zoom}px`; menu.style.bottom = `${(innerHeight - at.top) / zoom + 6}px`;
  fit(menu);
  const mine = menu;
  api("/api/voice/other", { word }).then((r) => { if (menu === mine) more.replaceWith(...(r.words.length ? r.words.map(choice) : [h("span", { class: "muted small" }, "No other choice was heard.")])); }).catch(() => more.remove());
}

/** For the model. */
export function note() {
  const words = [...new Set(places().map((p) => bare(p.text)))];
  return words.length ? { unsure: words, note: `\n__NOTE__ [app note] The user dictated this message. The listener was not sure of these words and may have misheard them: ${words.map((w) => `"${w}"`).join(", ")}. If one of them looks odd, say how you understood it. Before a step that deletes, buys, sends or can not be undone rests on one of them, ask the user first.` } : {};
}
