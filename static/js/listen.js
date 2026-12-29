// Cuts what the microphone hears into pieces, at the pauses. Whether somebody speaks says a small model here in the page (vad.js). Whisper then writes each piece down, and Silero there throws out what is no voice.
import { RATE, loudness } from "./wav.js";
import { Vad, parse } from "./vad.js";
import { api } from "./api.js";

const FRAME = 512, BEFORE = 14, START = 4, SHORT = 6;                      // 32 ms; kept from before the first word; frames of speech that begin a piece; that a piece needs
const PATIENCE = [[20, 0], [14, .25], [8, .6]];                            // a piece so long (seconds) needs only so much silence: he sees his words sooner, and talk in the room can not hold it open
const FAR = .2;                                                            // speech much softer than his is the television or somebody else

const PART = 26, STILL = 9;                                                // .8 seconds between two looks at the running piece; not once he is quiet for .3

/** piece(samples, id, still) comes at each pause, still = seconds of silence at its end; part(samples, id), when it is set, about each second while he still talks; level(0..1, speaking) about ten times a second. pause: seconds of silence that end a piece. vad: vad.js, null = by loudness alone.
 *  By loudness a fan or the television looked like speech, because the browser turns the microphone up when he is silent: he waited 10 to 15 seconds for his words, and in noise half of them were lost (12-27 19:12). */
export class Pieces {
  constructor(piece, level = () => {}, pause = 1.1, vad = null) { Object.assign(this, { piece, level, pause, vad, rest: new Float32Array(0), old: [], now: null, floor: .004, top: 0, loud: 0, quiet: 0, many: 0, tick: 0, id: 0, part: null }); }

  take(samples) {
    const all = new Float32Array(this.rest.length + samples.length);
    all.set(this.rest); all.set(samples, this.rest.length);
    let i = 0;
    for (; i + FRAME <= all.length; i += FRAME) this.frame(all.slice(i, i + FRAME));
    this.rest = all.slice(i);
  }

  speech(f, v) {
    if (this.vad) return this.vad.step(f) > (this.now ? .35 : .5) && v > Math.max(.0015, this.now ? this.top * FAR : 0);
    const is = v > Math.max(.008, this.floor * 3);
    if (!is) this.floor = this.floor * .97 + v * .03;                       // the room, learned while nobody speaks
    else if (!this.now) this.floor = Math.min(this.floor * 1.01, .05);      // a noise that stays becomes part of the room
    return is;
  }

  frame(f) {
    const v = loudness(f), is = this.speech(f, v);
    if (++this.tick % 3 === 0) this.level(Math.min(1, v * 8), Boolean(this.now));
    if (!this.now) {
      this.old.push(f);
      if (this.old.length > BEFORE + START) this.old.shift();
      this.loud = is ? this.loud + 1 : Math.max(0, this.loud - 1);
      if (this.loud >= START) { this.now = this.old; this.old = []; this.quiet = 0; this.many = this.loud; this.top = v; this.id += 1; }
      return;
    }
    if (is) this.top = Math.max(v, this.top * .998);                        // his loudness, forgotten slowly
    this.now.push(f);
    this.quiet = is ? 0 : this.quiet + 1;
    this.many += is ? 1 : 0;
    if (this.part && this.now.length > 45 && this.now.length % PART === 0 && this.quiet < STILL) this.part(this.joined(this.now), `${this.born}-${this.id}`);
    const long = this.now.length * FRAME / RATE, enough = PATIENCE.find(([from]) => long >= from)?.[1] ?? this.pause;
    if (this.quiet * FRAME / RATE >= Math.min(enough, this.pause)) this.end();
  }

  end() {
    const parts = this.now, good = this.many >= SHORT, still = this.quiet * FRAME / RATE;
    this.now = null; this.loud = 0;
    if (!parts || !good) return;                                            // a click, a cough
    this.piece(this.joined(parts), `${this.born}-${this.id}`, still);
  }

  born = Date.now();
  joined(parts) { const out = new Float32Array(parts.length * FRAME); parts.forEach((p, n) => out.set(p, n * FRAME)); return out; }
}

let ears = null;
/** The model for vad.js, once for the page; null when it is not on the PC: then loudness has to do. */
async function vad() {
  ears ??= api("/api/voice/vad").then((r) => (r.data ? parse(Uint8Array.from(atob(r.data), (c) => c.charCodeAt(0)).buffer) : null)).catch(() => null);
  const w = await ears;
  if (!w) { ears = null; return null; }
  try { return new Vad(w); } catch { return null; }
}

const read = (key, usual) => { try { return JSON.parse(localStorage.getItem(key)) ?? usual; } catch { return usual; } };
export const device = () => read("voiceMic", "");
/** What the browser does with the sound first: takes the loudspeakers out (echo), hiss and fans (noise), and makes quiet speech louder (gain). None of them tells people apart, that is core/my_voice.py. "echo": only the first, for a good microphone that sounds dull with the others. */
export const cleaning = () => read("voiceClean", "all");
export function asked(device) {
  const c = cleaning();
  return { audio: { channelCount: 1, echoCancellation: c !== "off", noiseSuppression: c === "all", autoGainControl: c === "all", ...(device ? { deviceId: { ideal: device } } : {}) } };
}

/** Opens the microphone. Returns stop(). */
export async function open(device, pieces) {
  if (pieces.pause && !pieces.vad) pieces.vad = await vad();
  const stream = await navigator.mediaDevices.getUserMedia(asked(device));
  const ctx = new AudioContext({ sampleRate: RATE }), from = ctx.createMediaStreamSource(stream);
  await ctx.audioWorklet.addModule("/static/js/listen_worklet.js");
  const node = new AudioWorkletNode(ctx, "pieces");
  node.port.onmessage = (e) => pieces.take(e.data);
  from.connect(node);
  return () => { node.port.onmessage = null; stream.getTracks().forEach((t) => t.stop()); ctx.close(); };
}
