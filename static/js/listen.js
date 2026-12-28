// Cuts what the microphone hears into pieces, at the pauses. No model: it measures how loud it is against the room. Whisper then writes each piece down, and Silero there throws out what is no voice.
import { RATE, loudness } from "./wav.js";

const FRAME = 480, BEFORE = 14, START = 5, SHORT = 9, MOST = 26;            // 30 ms; kept from before the first word; loud frames that begin a piece; that a piece needs; seconds of the longest one

/** piece(samples) comes at each pause; level(0..1, speaking) about ten times a second. pause: seconds of silence that end a piece. */
export class Pieces {
  constructor(piece, level = () => {}, pause = 1.1) { Object.assign(this, { piece, level, pause, rest: new Float32Array(0), old: [], now: null, floor: .004, loud: 0, quiet: 0, many: 0, tick: 0 }); }

  take(samples) {
    const all = new Float32Array(this.rest.length + samples.length);
    all.set(this.rest); all.set(samples, this.rest.length);
    let i = 0;
    for (; i + FRAME <= all.length; i += FRAME) this.frame(all.slice(i, i + FRAME));
    this.rest = all.slice(i);
  }

  frame(f) {
    const v = loudness(f), is = v > Math.max(.008, this.floor * 3);
    if (!is) this.floor = this.floor * .97 + v * .03;                       // the room, learned while nobody speaks
    else if (!this.now) this.floor = Math.min(this.floor * 1.01, .05);      // a noise that stays becomes part of the room
    if (++this.tick % 3 === 0) this.level(Math.min(1, v * 8), Boolean(this.now));
    if (!this.now) {
      this.old.push(f);
      if (this.old.length > BEFORE + START) this.old.shift();
      this.loud = is ? this.loud + 1 : Math.max(0, this.loud - 1);
      if (this.loud >= START) { this.now = this.old; this.old = []; this.quiet = 0; this.many = this.loud; }
      return;
    }
    this.now.push(f);
    this.quiet = is ? 0 : this.quiet + 1;
    this.many += is ? 1 : 0;
    const long = this.now.length * FRAME / RATE;
    if (this.quiet * FRAME / RATE >= (long > MOST ? .25 : this.pause) || long > MOST + 8) this.end();
  }

  end() {
    const parts = this.now, good = this.many >= SHORT;
    this.now = null; this.loud = 0;
    if (!parts || !good) return;                                            // a click, a cough
    const out = new Float32Array(parts.length * FRAME);
    parts.forEach((p, n) => out.set(p, n * FRAME));
    this.piece(out);
  }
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
  const stream = await navigator.mediaDevices.getUserMedia(asked(device));
  const ctx = new AudioContext({ sampleRate: RATE }), from = ctx.createMediaStreamSource(stream);
  await ctx.audioWorklet.addModule("/static/js/listen_worklet.js");
  const node = new AudioWorkletNode(ctx, "pieces");
  node.port.onmessage = (e) => pieces.take(e.data);
  from.connect(node);
  return () => { node.port.onmessage = null; stream.getTracks().forEach((t) => t.stop()); ctx.close(); };
}
