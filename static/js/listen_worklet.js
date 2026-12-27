// Hands the sound of the microphone over in pieces of about a tenth of a second.
registerProcessor("pieces", class extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(1600); this.n = 0; }
  process([input]) {
    const s = input[0];
    if (s) for (let i = 0; i < s.length; i++) { this.buf[this.n++] = s[i]; if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice()); this.n = 0; } }
    return true;
  }
});
