// The microphone beside the message box: click, speak, click. What was said is put into the box as text. Everything happens on this PC (core/voice.py).
import { api, h, $ } from "./api.js";

const RATE = 16000, SILENT = 0.004;
let recorder = null, state = "idle", put = () => {}, tell = () => {}, canceled = false;

/** write(text, send) puts it into the box; say(text) shows a line under the chat. */
export function init(write, say) {
  put = write; tell = say;
  $("micBtn").onclick = () => (state === "on" ? stop() : state === "idle" ? start() : null);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state === "on") { canceled = true; stop(); }
    if (e.ctrlKey && e.shiftKey && e.code === "Space" && !$("view-chat").classList.contains("hidden")) { e.preventDefault(); $("micBtn").click(); }
  });
}

function look(now) {
  state = now;
  const b = $("micBtn"), text = { idle: "Speak (Ctrl+Shift+Space)", on: "Listening. Click when you are done, Esc throws it away", busy: "Writing down what you said" }[now];
  b.className = `mic ${now}`;
  b.title = text;
  b.setAttribute("aria-label", text);
  b.setAttribute("aria-pressed", String(now === "on"));
}

async function start() {
  look("busy");
  try {
    const v = await api("/api/voice");
    if (!v.ready) { look("idle"); return setup(v); }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    const parts = [];
    canceled = false;
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => parts.push(e.data);
    recorder.onstop = () => { stream.getTracks().forEach((t) => t.stop()); heard(new Blob(parts, { type: recorder.mimeType }), v.send); };
    recorder.start();
    look("on");
    tell("Listening. Click the microphone when you are done.");
  } catch (e) {
    look("idle");
    tell(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address, or Windows Settings, Privacy, Microphone." : e.name === "NotFoundError" ? "No microphone was found." : e.message);
  }
}

const stop = () => { if (recorder?.state === "recording") recorder.stop(); };

async function heard(blob, send) {
  if (canceled) { look("idle"); return tell(""); }
  look("busy");
  tell("Writing down what you said");
  try {
    const wav = await toWav(blob);
    if (!wav) return tell("Nothing was heard. Is it the right microphone?");
    const { text } = await api("/api/voice", { sound: wav });
    tell(text ? "" : "No words were heard.");
    if (text) put(text, send);
  } catch (e) { tell(e.message); } finally { look("idle"); }
}

/** One channel, 16 kHz, 16 bit: what whisper.cpp reads. null = silence. */
async function toWav(blob) {
  const ctx = new AudioContext({ sampleRate: RATE });
  try {
    const s = (await ctx.decodeAudioData(await blob.arrayBuffer())).getChannelData(0);
    let loud = 0;
    for (let i = 0; i < s.length; i += 400) { let sum = 0, n = Math.min(400, s.length - i); for (let k = 0; k < n; k++) sum += s[i + k] ** 2; loud = Math.max(loud, Math.sqrt(sum / n)); }
    if (loud < SILENT) return null;
    const out = new DataView(new ArrayBuffer(44 + s.length * 2));
    const word = (at, t) => [...t].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
    word(0, "RIFF"); out.setUint32(4, 36 + s.length * 2, true); word(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); word(36, "data"); out.setUint32(40, s.length * 2, true);
    for (let i = 0; i < s.length; i++) out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s[i])) * 32767, true);
    const bytes = new Uint8Array(out.buffer);
    let text = "";
    for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return btoa(text);
  } finally { ctx.close(); }
}

/** From the Tools page: the same window, also to get another one later. */
export const openSetup = async () => setup(await api("/api/voice"));

/** The first time: what would be downloaded, and from where. Nothing starts before his click. */
function setup(v) {
  let model = "small", timer = null;
  const box = h("dialog", { class: "dialog", "aria-label": "Speak to the model" });
  const close = () => { clearTimeout(timer); box.close(); box.remove(); };
  const line = h("div", { class: "muted small", role: "status" });
  const go = h("button", { type: "button", class: "btn small primary" }, "Download");
  const paint = (s) => {
    line.textContent = s.error || s.text || "";
    go.disabled = s.running;
    if (s.ready && !s.running) { close(); tell("Ready. Click the microphone and speak."); return; }
    if (s.running) timer = setTimeout(async () => { try { paint(await api("/api/voice")); } catch { timer = setTimeout(() => paint(s), 2000); } }, 1000);
  };
  go.onclick = async () => { try { paint(await api("/api/voice/get", { model })); } catch (e) { line.textContent = e.message; } };
  box.append(h("h3", {}, "Speak to the model"),
    h("p", {}, "Your voice is turned into text on this PC. Nothing is sent out and no sound is kept. For that, two things are downloaded once:"),
    h("p", { class: "muted small" }, `1. The program whisper.cpp, under 10 MB, from ${v.from.program}`, h("br"), `2. A listening model, from ${v.from.model}:`),
    ...v.models.map((m) => h("label", { class: "voice-model" }, h("input", { type: "radio", name: "voice", value: m.id, checked: m.id === model, onchange: () => { model = m.id; } }),
      h("span", {}, `${m.mb} MB. ${m.text}${v.here.includes(m.id) ? " (is here)" : ""}`))),
    line, h("div", { class: "row" }, go, h("button", { type: "button", class: "btn small", onclick: close }, "Close")));
  document.body.append(box);
  box.addEventListener("cancel", close);
  box.showModal();
  if (v.running) paint(v);
}
