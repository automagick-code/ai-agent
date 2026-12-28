// Does somebody speak in these 32 milliseconds? The small model Silero (MIT), reckoned here in the page. The file is the one whisper.cpp uses (ggml-silero-*.bin, under 1 MB), it came with the listening program; nothing more is loaded.
// Loudness alone could not tell him from a fan or the television (12-27 19:12: he waited 10 to 15 seconds, and in noise half of his words were lost). About 0.7 million multiplications for each step, well under a millisecond.
const STEP = 512, LEFT = 64, RIGHT = 64, WIN = 256, HOP = 128, BINS = 129, H = 128;
const sig = (x) => 1 / (1 + Math.exp(-x));

function half(h) {
  const e = (h >> 10) & 31, f = h & 1023, s = h & 32768 ? -1 : 1;
  return e === 0 ? s * f * 2 ** -24 : e === 31 ? (f ? NaN : s * Infinity) : s * (1 + f / 1024) * 2 ** (e - 15);
}

/** The weights out of the file, by name. */
export function parse(buffer) {
  const v = new DataView(buffer), out = {}; let at = 0;
  const int = () => { at += 4; return v.getInt32(at - 4, true); }, word = (n) => { at += n; return new TextDecoder().decode(new Uint8Array(buffer, at - n, n)); };
  if (int() !== 0x67676d6c) throw new Error("This is no Silero file.");
  word(int()); at += 12;
  if (int() !== STEP) throw new Error("This Silero file is of another kind.");
  int(); const layers = int(); at += layers * 12 + 16;
  while (at + 12 <= buffer.byteLength) {
    const dims = int(), length = int(), type = int(), shape = []; for (let i = 0; i < dims; i++) shape.push(int());
    const name = word(length), n = shape.reduce((a, b) => a * b, 1), w = new Float32Array(n);
    if (type === 1) for (let i = 0; i < n; i++) w[i] = half(v.getUint16(at + 2 * i, true)); else for (let i = 0; i < n; i++) w[i] = v.getFloat32(at + 4 * i, true);
    at += n * (type === 1 ? 2 : 4); out[name] = w;
  }
  return out;
}

/** x: [channels][time] in one row. Kernel 3, one zero at each side, then only what is above zero. */
function conv(x, from, time, weight, bias, to, hop) {
  const long = Math.floor((time - 1) / hop) + 1, out = new Float32Array(to * long);
  for (let c = 0; c < to; c++) for (let t = 0; t < long; t++) {
    let s = bias[c]; const mid = t * hop;
    for (let k = 0; k < 3; k++) { const p = mid + k - 1; if (p < 0 || p >= time) continue; for (let i = 0; i < from; i++) s += weight[(c * from + i) * 3 + k] * x[i * time + p]; }
    out[c * long + t] = s > 0 ? s : 0;
  }
  return [out, long];
}

export class Vad {
  constructor(weights) {
    const w = weights, find = (...bits) => { const k = Object.keys(w).find((n) => bits.every((b) => n.includes(b))); if (!k) throw new Error(`Silero: ${bits.join(" ")} is missing`); return w[k]; };
    this.basis = find("stft"); this.enc = [0, 1, 2, 3].map((n) => [find(`encoder.${n}`, "weight"), find(`encoder.${n}`, "bias")]);
    this.ih = find("weight_ih"); this.ihb = find("bias_ih"); this.hh = find("weight_hh"); this.hhb = find("bias_hh");
    const end = Object.keys(w).filter((n) => /decoder/.test(n) && !/_ih|_hh/.test(n)); this.last = w[end.find((n) => n.endsWith("weight"))]; this.lastb = w[end.find((n) => n.endsWith("bias"))];
    this.reset();
  }

  reset() { this.h = new Float32Array(H); this.c = new Float32Array(H); this.before = new Float32Array(LEFT); this.rest = new Float32Array(0); }

  /** 512 samples at 16 kHz -> 0 to 1. */
  step(x) {
    const s = new Float32Array(LEFT + STEP + RIGHT); s.set(this.before); s.set(x, LEFT);
    for (let i = 0; i < RIGHT; i++) s[LEFT + STEP + i] = x[STEP - 2 - i];
    this.before = x.slice(STEP - LEFT);
    let time = 4, a = new Float32Array(BINS * time);
    for (let t = 0; t < time; t++) for (let b = 0; b < BINS; b++) {
      let re = 0, im = 0; const r = b * WIN, m = (b + BINS) * WIN, o = t * HOP;
      for (let i = 0; i < WIN; i++) { re += this.basis[r + i] * s[o + i]; im += this.basis[m + i] * s[o + i]; }
      a[b * time + t] = Math.sqrt(re * re + im * im);
    }
    let from = BINS;
    for (const [n, [to, hop]] of [[128, 1], [64, 2], [64, 2], [128, 1]].entries()) { [a, time] = conv(a, from, time, this.enc[n][0], this.enc[n][1], to, hop); from = to; }
    const g = new Float32Array(4 * H);
    for (let j = 0; j < 4 * H; j++) { let v = this.ihb[j] + this.hhb[j]; for (let k = 0; k < H; k++) v += this.ih[j * H + k] * a[k * time] + this.hh[j * H + k] * this.h[k]; g[j] = v; }
    let p = this.lastb[0];
    for (let k = 0; k < H; k++) {
      this.c[k] = sig(g[H + k]) * this.c[k] + sig(g[k]) * Math.tanh(g[2 * H + k]);
      this.h[k] = sig(g[3 * H + k]) * Math.tanh(this.c[k]);
      if (this.h[k] > 0) p += this.last[k] * this.h[k];
    }
    return sig(p);
  }
}
