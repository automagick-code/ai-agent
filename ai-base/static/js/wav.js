// One channel, 16 kHz, 16 bit, as text: what whisper.cpp reads.
export const RATE = 16000;

export function loudness(s, from = 0, to = s.length) { let sum = 0; for (let i = from; i < to; i++) sum += s[i] * s[i]; return Math.sqrt(sum / Math.max(1, to - from)); }

export function encode(s) {
  const out = new DataView(new ArrayBuffer(44 + s.length * 2)), word = (at, t) => [...t].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
  word(0, "RIFF"); out.setUint32(4, 36 + s.length * 2, true); word(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); word(36, "data"); out.setUint32(40, s.length * 2, true);
  for (let i = 0; i < s.length; i++) out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s[i])) * 32767, true);
  const bytes = new Uint8Array(out.buffer);
  let text = "";
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(text);
}
