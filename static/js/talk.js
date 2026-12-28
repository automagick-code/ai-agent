// Talking without the mouse: it waits for the wake words, writes down what he says piece by piece (he sees it in the message box), does his orders, sends when he says so, and reads the answer aloud. "Go to sleep" ends it.
// Two places for his words: the message box ("agent"), or wherever his cursor is, in any program ("cursor", core/dictate.py). He changes it by voice, beside the headphones, or on the page Voice.
// He stops to think: a pause only ends a piece, never the message. All on this PC (core/voice.py, core/said_orders.py).
import { api, h, $ } from "./api.js";
import { row } from "./opts.js";
import { encode } from "./wav.js";
import { Pieces, open } from "./listen.js";
import * as aloud from "./aloud.js";
import * as teach from "./teach.js";
import { leftOut } from "./left_out.js";

let end = null, state = "off", queue = [], working = false, waiting = 0, pinned = "", last = "", host = null, wake = "hey agent", idle = 0, beat = null, talks = false, told = 0, set = { turn: 0, far: 2, awake: 10 };
let place = "agent", pause = 1.1, beats = 0, conversation = "";
try { place = localStorage.getItem("talkPlace") === "cursor" ? "cursor" : "agent"; } catch { /* usual */ }
const PLACES = [["agent", "To the agent"], ["cursor", "Where my cursor is"]], SHORT = { agent: "Agent", cursor: "Cursor" }, CURSOR = "Dictating. Click into any text box and talk. \"Send it\" presses Enter, \"talk to the agent\" comes back here.";
const ENOUGH = 16000 * 25;                                                  // pieces that wait are written down together, up to 25 seconds
const TEXT = { asleep: () => `Asleep. Say "${wake}".`, awake: () => place === "cursor" ? (pinned ? `Your words go to ${pinned}, wherever you click. "Unpin" ends that.` : CURSOR) : "Listening. Say \"send it\" when you are done, \"go to sleep\" to end." };

/** page: { box(): text, set(text), send(), answer(): last answer, allow(yes): boolean, tell(text), busy(), far(): how far the work is } */
export function init(page) {
  host = page;
  $("talkBtn").onclick = () => (state === "off" ? start() : stop());
  $("talkBtn").before(h("span", { class: "talk-where hidden" }, chooser("by-mic"), keeper()));
  aloud.onChange(paint);
}
export const on = () => state !== "off";
const watch = (on_) => api("/api/voice/cursor", { on: on_ }).catch((e) => { if (on_) host.tell(e.message); });

/** Where his words go from now on. */
export function setPlace(to) {
  const was = place; place = to;
  try { localStorage.setItem("talkPlace", to); } catch { /* not kept */ }
  last = "";
  if (to === "agent" && pinned) { pinned = ""; api("/api/voice/pin", { on: false }).catch(() => {}); }
  if (state !== "off") { if (to === "cursor") watch(true); else if (was === "cursor") watch(false); if (to !== was) tone(to === "cursor"); host.tell(TEXT[state]()); }
  paint();
}

/** One window keeps his words while he clicks elsewhere (core/dictate_pin.py). mine: he clicked here, so the window he used before is meant. */
export async function pin(on_, mine = document.hasFocus()) {
  try {
    pinned = (await api("/api/voice/pin", { on: on_, mine })).pin;
    if (on_ && place !== "cursor") return setPlace("cursor");
    if (state !== "off") { tone(on_); host.tell(TEXT[state]()); }
  } catch (e) { host.tell(e.message); }
  paint();
}
const keeper = (text = "") => h("button", { type: "button", class: "step talk-pin", "data-free": text || "Pin", onclick: (e) => { e.currentTarget.blur(); pin(!pinned, true); } });

/** Two buttons, one lit: beside the headphones while it listens, and on the page Voice. */
const chooser = (more = "") => h("span", { class: "steps talk-place " + more, role: "group", "aria-label": "Where your words go" }, PLACES.map(([id, text]) => h("button", { type: "button", class: "step", "data-place": id, onclick: (e) => { setPlace(id); e.currentTarget.blur(); }, title: text }, more ? SHORT[id] : text)));

function paint(level = 0, speaking = false) {
  if (typeof speaking === "boolean") { if (speaking && !aloud.speaking()) idle = Date.now(); talks = speaking; }
  const b = $("talkBtn"), text = { off: "Talk without the mouse", asleep: `Waiting for "${wake}". Click to switch off`, awake: "Listening to you. Click to switch off" }[state];
  b.className = `mic talk ${state}`;
  b.title = text; b.setAttribute("aria-label", text); b.setAttribute("aria-pressed", String(state !== "off"));
  b.style.setProperty("--level", typeof level === "number" ? level.toFixed(2) : 0);
  b.classList.toggle("speaking", speaking === true);
  document.querySelector(".talk-where")?.classList.toggle("hidden", state === "off");
  for (const p of document.querySelectorAll(".talk-pin")) { p.textContent = pinned ? `Pinned: ${pinned}` : p.dataset.free; p.classList.toggle("selected", Boolean(pinned)); p.setAttribute("aria-pressed", String(Boolean(pinned))); p.title = pinned ? "Your words go there, wherever you click. Click to let it go." : "Your words stay with the window you used last, while you click elsewhere. By voice, in that window: \"stay here\"."; }
  for (const s of document.querySelectorAll(".talk-place .step")) { const lit = s.dataset.place === place; s.classList.toggle("selected", lit); s.setAttribute("aria-pressed", String(lit)); }
  for (const s of document.querySelectorAll(".talk-on")) s.checked = state !== "off";
}

function go(to, tell = true) { state = to; idle = Date.now(); paint(); if (tell) host.tell(TEXT[to]?.() || ""); }

/** Two soft tones up or down, so he hears from the other room that it woke up or fell asleep. */
function tone(up) {
  try {
    const c = new AudioContext(), g = c.createGain(); g.gain.value = .06; g.connect(c.destination);
    (up ? [520, 780] : [620, 410]).forEach((f, i) => { const o = c.createOscillator(); o.frequency.value = f; o.connect(g); o.start(c.currentTime + i * .13); o.stop(c.currentTime + i * .13 + .11); });
    setTimeout(() => c.close(), 700);
  } catch { /* no tone */ }
}

async function start() {
  try {
    const v = await api("/api/voice?soon=1");
    if (!v.ready) return host.setup(v);
    wake = v.wake || "hey agent"; set = { turn: v.turn, far: v.far, awake: v.awake }; told = Date.now();
    pause = Number(localStorage.getItem("voicePause")) || 1.1;
    end = await open(host.microphone(), new Pieces(heard, (l, s) => paint(l, s), pause));
    last = ""; conversation = String(Date.now());
    if (place === "cursor") watch(true);
    go("awake");
    tone(true);
    beat = setInterval(look, 1000);
  } catch (e) { host.tell(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address." : e.message); }
  finally { paint(); }
}

/** Once a second: is it its turn, is there something to say about long work, has he gone away? */
function look() {
  const still = (Date.now() - idle) / 1000, box = place === "cursor" ? "" : host.box().trim();
  if (place === "cursor" && ++beats % 30 === 0) watch(true);
  if (!host.busy() || aloud.speaking()) told = Date.now();
  if (talks || waiting || aloud.speaking()) return;
  if (state === "awake" && box && set.turn && still > set.turn) { idle = Date.now(); last = ""; return void host.send(); }
  if (set.far && !box && Date.now() - told > set.far * 60000) { told = Date.now(); return void aloud.read(`Still working. ${host.far()}`); }
  if (state === "awake" && set.awake && !box && !host.busy() && still > set.awake * 60) { go("asleep"); tone(false); }
}

export function stop() { if (place === "cursor") watch(false); end?.(); end = null; clearInterval(beat); aloud.stop(); state = "off"; paint(); host.tell(""); }

/** A piece between two pauses. They are written down one after the other, in the order he said them. */
function heard(samples) {
  const during = aloud.speaking(), spoken = aloud.spoken(), asleep = state === "asleep", ended = Date.now() - pause * 1000;
  if (asleep && samples.length > 16000 * 12) return;                         // a talk in the room, no call
  const before = queue.at(-1);
  if (before && before.asleep === asleep && before.spoken === spoken && !asleep && before.samples.length + samples.length < ENOUGH) { const both = new Float32Array(before.samples.length + samples.length); both.set(before.samples); both.set(samples, before.samples.length); Object.assign(before, { samples: both, ended }); }
  else { queue.push({ samples, during, spoken, asleep, ended }); waiting += 1; }
  if (!asleep) host.tell("Writing down what you said");
  work();
}

/** One request after the other, so that everything stands in the order he said it. */
async function work() {
  if (working) return;
  working = true;
  while (queue.length) { await write(queue.shift()); waiting -= 1; }
  working = false;
  if (state === "awake" && !aloud.speaking()) setTimeout(() => { if (!waiting && state === "awake") host.tell(TEXT.awake()); }, 2500);
}

async function write({ samples, during, spoken, asleep, ended }) {
  try {
    const box = host.box();
    if (!end) return;
    const r = await api("/api/voice", { sound: encode(samples), box, last, asleep, spoken, talk: conversation, ...(place === "cursor" ? { cursor: true, ago: (Date.now() - ended) / 1000 } : {}) });
    if (place === "cursor" && typeof r.pin === "string" && r.pin !== pinned) { pinned = r.pin; paint(); }
    if (r.said && place === "cursor" && !r.missed) r.said = `${r.said}, ${((Date.now() - ended) / 1000).toFixed(1)} seconds after your last word${r.slow ? `. It took ${r.slow}` : ""}`;
    leftOut(samples, r, host, (r_, before) => use(r_, false, false, before));
    if (r.text || r.do || r.woke || r.place || r.said || !r.left?.length) await use(r, asleep, during, box);
  } catch (e) { host.tell(e.message); }
}

/** What came back is done. before: the box as it was sent; what he typed meanwhile stays. */
export async function use(r, asleep, during, before) {
  if (r.do === "asleep") {                                                   // while it reads aloud it hears itself: only "stop" and the wake words count then
    if (during && /^\W*(?:stop|stop (?:talking|reading)|be quiet|quiet|enough|shut up)\W*$/i.test(r.raw || "")) aloud.stop();
    return;
  }
  if (r.into) aloud.stop();
  if (r.woke) { aloud.stop(); if (asleep) { go("awake"); tone(true); } }
  idle = Date.now();
  last = r.last;
  if (r.box !== before) host.set(host.box() === before ? r.box : r.text ? `${host.box().trimEnd()} ${r.text}` : host.box());
  if (r.said) host.tell(r.said);
  if (r.missed) tone(false);
  if (r.place === "pin" || r.place === "unpin" || r.do === "pin" || r.do === "unpin") return void pin((r.place || r.do) === "pin");
  const to = r.place || (r.do === "cursor" || r.do === "agent" ? r.do : "");
  if (to) { setPlace(to); if (!on()) return void start(); if (r.do === to || !r.box.trim()) return; }
  const step = { slower: ["rate", -.2], faster: ["rate", .2], louder: ["volume", .2], softer: ["volume", -.2] }[r.do];
  if (step) { aloud.change({ [step[0]]: aloud.settings()[step[0]] + step[1] }); return void aloud.read("Like this?"); }
  if (r.do === "teach" || r.do === "taught") return void teach.said(r.do, r.name, host.tell);
  if (r.do === "send") { if (host.box().trim()) { last = ""; host.send(); } }
  else if (r.do === "sleep") { aloud.stop(); if (on()) { go("asleep"); tone(false); } }
  else if (r.do === "quiet") aloud.stop();
  else if (r.do === "read") aloud.read(host.answer() || "There is no answer yet.");
  else if (r.do === "readbox") aloud.read(host.box() || "The box is empty.");
  else if (r.do === "allow" || r.do === "deny") host.allow(r.do === "allow") || host.tell("Nothing waits for your yes.");
}

/** A reply has ended, or it waits for his Allow. */
export function answered(text, asks = false) { if (on()) { idle = Date.now(); aloud.read(asks ? `${text}. Say: allow it, or: deny it.` : aloud.short(text)); } else if (aloud.settings().on) aloud.read(text); }

/** The part of the window "Speaking and listening". */
export function panel() {
  setTimeout(paint);
  const top = [row("Listen", "The same as the headphones in the chat. It goes on when you use another program, as long as this window is open.", h("input", { type: "checkbox", class: "switch talk-on", role: "switch", "aria-label": "Listen", onchange: (e) => (e.target.checked ? start() : stop()) })),
    row("Your words go", "\"To the agent\": into the message box of the chat. \"Where my cursor is\": click into a text box of any program and talk; the text is typed there after each pause. By voice: \"dictate anywhere\" and \"talk to the agent\" (or \"hey agent\"). Nothing is sent before you say \"send it\" or \"press enter\". \"Scratch that\" and \"change lama to llama\" work on what it has typed since your last click. A program that runs as administrator takes no text.", chooser()),
    row("Keep one window", "Your words go on into one window while you click through another program: click into its text box and say \"stay here\", or click this button and it takes the window you used last. When your hands rest for half a second, that window comes to the front for a moment, takes the text, and you are back where you were. \"Unpin\" or a second click ends it.", keeper("Pin the window I used last"))];
  const shown = h("b", {}, localStorage.getItem("voicePause") || "1.1");
  return [...top, row("Pause before it is written down", "Counts while you talk without the mouse. It only decides when a piece of what you said is put into the box. It never sends, and it never ends the listening: that is \"Go to sleep after\" below. The microphone button (dictation) has no pause at all: it listens until you click it again.",
    h("span", { class: "answer-wrap" }, h("input", { type: "range", min: .6, max: 10, step: .1, value: shown.textContent, "aria-label": "Pause before it is written down", oninput: (e) => { shown.textContent = e.target.value; try { localStorage.setItem("voicePause", e.target.value); } catch { /* usual */ } } }), h("span", {}, shown, " seconds")))];
}
