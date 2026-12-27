// Reads answers aloud with the voices of Windows, on this PC. Voices that send the text away (marked as not local) are not offered.
import { h } from "./api.js";

const KEY = "voiceOut", USUAL = { on: false, voice: "", rate: 1, pitch: 1, volume: 1 };
let set = USUAL, queue = [], now = null, told = () => {}, just = [];
try { set = { ...USUAL, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { /* the usual ones */ }

export const can = () => "speechSynthesis" in window;
export const settings = () => set;
export const speaking = () => Boolean(now || queue.length);
export const onChange = (fn) => { told = fn; };
export function change(more) {
  set = { ...set, ...more };
  for (const [k, low, high] of [["rate", .5, 2.5], ["pitch", .3, 2], ["volume", 0, 1]]) set[k] = Math.round(Math.min(high, Math.max(low, set[k])) * 100) / 100;
  try { localStorage.setItem(KEY, JSON.stringify(set)); } catch { /* until the page is closed */ }
}
export const voices = () => (can() ? speechSynthesis.getVoices().filter((v) => v.localService) : []);

/** What is worth hearing of an answer: no code, no signs of tables and lists, no addresses. */
export function plain(text) {
  return String(text).replace(/```[\s\S]*?(?:```|$)/g, "\nHere is a piece of code.\n").replace(/^\s*\|?[\s:|-]+\|?\s*$/gm, "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/https?:\/\/\S+/g, "a web address")
    .replace(/[A-Za-z]:\\(?:[^\\\s`"]+\\)*([^\\\s`"]+)/g, "$1").replace(/^\s{0,3}(?:#{1,6}|>|[-*+]|\d+[.)])\s+/gm, "").replace(/^\s*\||\|\s*$/gm, "").replace(/[ \t]*\|[ \t]*/g, ", ").replace(/[*_`~#]+/g, "").replace(/[ \t]+/g, " ").replace(/\n{2,}/g, "\n").trim();
}

/** Sentence by sentence, so it can be stopped at once and long texts do not break off. */
export const sentences = (text) => plain(text).split(/(?<=[.!?:])\s+|\n+/).flatMap((s) => (s.length > 260 ? s.match(/.{1,240}(?:[,;]\s|\s|$)/g) || [s] : [s])).map((s) => s.trim()).filter((s) => /[\p{L}\d]/u.test(s));

/** The last sentences it read or is reading: what the microphone may have heard of them. */
export const spoken = () => (speaking() ? just.join(" ") : "");

/** An answer in a talk: what stands above a line of ---, else its first sentences. The rest he sees. */
export function short(text) {
  const parts = String(text).split(/^\s*-{3,}\s*$/m), first = parts[0].trim() ? parts[0] : String(text), all = sentences(first);
  let n = 0, size = 0;
  while (n < all.length && (n < 1 || n < 4 && size + all[n].length < 420)) size += all[n++].length;
  return all.slice(0, n).join("\n") + (n < all.length || parts.slice(1).join("").trim() ? "\nThe rest is on the screen." : "");
}

export function stop() { queue = []; now = null; if (can()) speechSynthesis.cancel(); told(); }

export function read(text) {
  if (!can()) return false;
  stop();
  queue = sentences(text);
  next();
  return queue.length > 0 || Boolean(now);
}

function next() {
  const text = queue.shift();
  if (!text) { now = null; return told(); }
  just = [...just, text].slice(-3);
  const u = now = new SpeechSynthesisUtterance(text), v = voices().find((x) => x.name === set.voice) || voices().find((x) => /^en/i.test(x.lang)) || voices()[0];
  if (v) { u.voice = v; u.lang = v.lang; }
  Object.assign(u, { rate: set.rate, pitch: set.pitch, volume: set.volume });
  u.onend = u.onerror = () => { if (now === u) next(); };
  speechSynthesis.speak(u);
  told();
}

/** Under an answer: read it, and stop again. */
export const button = (text) => (can() ? h("button", { type: "button", class: "link small", title: "Read this aloud, click again to stop", onclick: () => (speaking() ? stop() : read(text)) }, "Read aloud") : "");

/** The part of the window "Speaking and listening". */
export function panel() {
  if (!can()) return h("p", { class: "muted small" }, "This browser can not read aloud.");
  const pick = h("select", { "aria-label": "Voice", onchange: (e) => change({ voice: e.target.value }) });
  const fill = () => pick.replaceChildren(...voices().map((v) => h("option", { value: v.name, selected: v.name === set.voice }, `${v.name.replace(/^Microsoft | Desktop$/g, "")} (${v.lang})`)));
  fill();
  speechSynthesis.addEventListener?.("voiceschanged", fill);
  const slide = (key, label, min, max) => { const shown = h("b", {}, String(set[key])); return h("label", { class: "row small" }, h("span", { style: "min-width:5em" }, label), h("input", { type: "range", min, max, step: .05, value: set[key], oninput: (e) => { change({ [key]: Number(e.target.value) }); shown.textContent = String(set[key]); } }), shown); };
  return h("div", {}, h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: set.on, onchange: (e) => change({ on: e.target.checked }) }), h("span", {}, "Read every answer aloud (while you talk without the mouse it always does)")),
    h("label", { class: "voice-model" }, h("span", {}, "Voice "), pick), slide("rate", "Speed", .5, 2.5), slide("pitch", "Pitch", .3, 2), slide("volume", "Volume", 0, 1),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => read("Hello. This is how I sound. You can change the speed, the pitch and the volume.") }, "Try it"), h("button", { type: "button", class: "btn small", onclick: stop }, "Stop")),
    h("p", { class: "muted small" }, "These are the voices of Windows. More of them, also free ones that sound better: Windows Settings, Time & language, Speech, Add voices."));
}
