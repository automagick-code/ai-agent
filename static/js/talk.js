// Talking without the mouse: it waits for the wake words, writes down what he says piece by piece (he sees it in the message box), does his orders, sends when he says so, and reads the answer aloud. "Go to sleep" ends it.
// He stops to think: a pause only ends a piece, never the message. All on this PC (core/voice.py, core/said_orders.py).
import { api, h, $ } from "./api.js";
import { encode } from "./wav.js";
import { Pieces, open } from "./listen.js";
import * as aloud from "./aloud.js";

let end = null, state = "off", line = Promise.resolve(), waiting = 0, last = "", host = null, wake = "hey agent", idle = 0, beat = null, talks = false, told = 0, set = { turn: 0, far: 2, awake: 10 };
const TEXT = { asleep: () => `Asleep. Say "${wake}".`, awake: () => "Listening. Say \"send it\" when you are done, \"go to sleep\" to end." };

/** page: { box(): text, set(text), send(), answer(): last answer, allow(yes): boolean, tell(text), busy(), far(): how far the work is } */
export function init(page) {
  host = page;
  $("talkBtn").onclick = () => (state === "off" ? start() : stop());
  aloud.onChange(paint);
}
export const on = () => state !== "off";

function paint(level = 0, speaking = false) {
  if (typeof speaking === "boolean") { if (speaking && !aloud.speaking()) idle = Date.now(); talks = speaking; }
  const b = $("talkBtn"), text = { off: "Talk without the mouse", asleep: `Waiting for "${wake}". Click to switch off`, awake: "Listening to you. Click to switch off" }[state];
  b.className = `mic talk ${state}`;
  b.title = text; b.setAttribute("aria-label", text); b.setAttribute("aria-pressed", String(state !== "off"));
  b.style.setProperty("--level", typeof level === "number" ? level.toFixed(2) : 0);
  b.classList.toggle("speaking", speaking === true);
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
    const v = await api("/api/voice");
    if (!v.ready) return host.setup(v);
    wake = v.wake || "hey agent"; set = { turn: v.turn, far: v.far, awake: v.awake }; told = Date.now();
    const pause = Number(localStorage.getItem("voicePause")) || 1.1;
    end = await open(host.microphone(), new Pieces(heard, (l, s) => paint(l, s), pause));
    last = "";
    go("awake");
    tone(true);
    beat = setInterval(look, 1000);
  } catch (e) { host.tell(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address." : e.message); }
}

/** Once a second: is it its turn, is there something to say about long work, has he gone away? */
function look() {
  const still = (Date.now() - idle) / 1000, box = host.box().trim();
  if (!host.busy() || aloud.speaking()) told = Date.now();
  if (talks || waiting || aloud.speaking()) return;
  if (state === "awake" && box && set.turn && still > set.turn) { idle = Date.now(); last = ""; return void host.send(); }
  if (set.far && !box && Date.now() - told > set.far * 60000) { told = Date.now(); return void aloud.read(`Still working. ${host.far()}`); }
  if (state === "awake" && set.awake && !box && !host.busy() && still > set.awake * 60) { go("asleep"); tone(false); }
}

export function stop() { end?.(); end = null; clearInterval(beat); aloud.stop(); state = "off"; paint(); host.tell(""); }

/** A piece between two pauses. They are written down one after the other, in the order he said them. */
function heard(samples) {
  const during = aloud.speaking(), spoken = aloud.spoken(), asleep = state === "asleep";
  if (asleep && samples.length > 16000 * 12) return;                         // a talk in the room, no call
  waiting += 1;
  if (!asleep) host.tell("Writing down what you said");
  line = line.then(async () => {
    try { const box = host.box(); if (end) await use(await api("/api/voice", { sound: encode(samples), box, last, asleep, spoken }), asleep, during, box); } catch (e) { host.tell(e.message); }
    waiting -= 1;
    if (!waiting && state === "awake" && !aloud.speaking()) setTimeout(() => { if (!waiting && state === "awake") host.tell(TEXT.awake()); }, 1500);
  });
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
  const step = { slower: ["rate", -.2], faster: ["rate", .2], louder: ["volume", .2], softer: ["volume", -.2] }[r.do];
  if (step) { aloud.change({ [step[0]]: aloud.settings()[step[0]] + step[1] }); return void aloud.read("Like this?"); }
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
  const shown = h("b", {}, localStorage.getItem("voicePause") || "1.1");
  return h("div", {}, h("p", { class: "small" }, "The headphones beside the microphone: talk without the mouse. It writes down what you say, piece by piece, and you see it in the box. Say \"send it\" to send. It answers aloud, in a few sentences; \"read it to me\" reads all of it. You can talk into its answer. \"Go to sleep\" ends it, the wake words bring it back."),
    h("label", { class: "row small" }, h("span", {}, "With the headphones: write down what I said after a pause of"), h("input", { type: "range", min: .6, max: 10, step: .1, value: shown.textContent, oninput: (e) => { shown.textContent = e.target.value; try { localStorage.setItem("voicePause", e.target.value); } catch { /* usual */ } } }), h("span", {}, shown, " seconds")),
    h("p", { class: "muted small" }, "This pause only decides when a piece is written into the box. It never sends, and it never ends the listening: that is \"Go to sleep after\" below, as long as you like. The microphone button beside it (dictation) has no pause at all: it listens until you click it again. While it waits for the wake words only short pieces are written down, compared, and forgotten at once."));
}
