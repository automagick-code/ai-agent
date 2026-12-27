// The microphone beside the message box: click, speak, click. What was said is put into the box as text. Everything happens on this PC (core/voice.py).
import { api, h, $ } from "./api.js";
import { RATE, encode } from "./wav.js";
import * as aloud from "./aloud.js";
import * as talk from "./talk.js";

const SILENT = 0.004;
const MIC = "voiceMic", SAID = "voiceSaid";                     // kept in this browser only
const keep = { get: (k, usual) => { try { return JSON.parse(localStorage.getItem(k)) ?? usual; } catch { return usual; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* not kept */ } } };
let recorder = null, state = "idle", last = "", page = null, tell = () => {}, canceled = false;

/** page: { box(), set(text), send(), answer(), allow(yes), busy(), tell(text) }, see talk.js. */
export function init(on) {
  page = on; tell = on.tell;
  talk.init({ ...on, setup, microphone: () => keep.get(MIC, "") });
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
  if (talk.on()) return tell("It is listening already. Just speak.");
  aloud.stop();
  look("busy");
  try {
    const v = await api("/api/voice");
    if (!v.ready) { look("idle"); return setup(v); }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, ...(keep.get(MIC, "") ? { deviceId: { ideal: keep.get(MIC, "") } } : {}) } });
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
    const before = page.box(), r = await api("/api/voice", { sound: wav, box: before, last });
    tell(r.said || (r.text || r.do || r.woke ? "" : "No words were heard."));
    if (r.text) keep.set(SAID, [{ at: Date.now(), text: r.text }, ...keep.get(SAID, [])].slice(0, 50));
    await talk.use(r, false, false, before);
    last = r.last;
    if (r.text && send && r.do !== "send") page.send();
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
    return encode(s);
  } finally { ctx.close(); }
}

/** From the Tools page: the same window, also to get another one later. */
export const openSetup = async () => setup(await api("/api/voice"));

/** Which microphone. The names are only there once the microphone was allowed. */
function mics() {
  const pick = h("select", { "aria-label": "Microphone", onchange: (e) => keep.set(MIC, e.target.value) }, h("option", { value: "" }, "The one Windows uses"));
  navigator.mediaDevices?.enumerateDevices().then((all) => all.filter((d) => d.kind === "audioinput" && d.label && !["default", "communications"].includes(d.deviceId)).forEach((d) => pick.append(h("option", { value: d.deviceId, selected: d.deviceId === keep.get(MIC, "") }, d.label)))).catch(() => {});
  return h("label", { class: "voice-model" }, h("span", {}, "Microphone "), pick);
}

/** What was dictated lately, to get it back. */
function said() {
  const rows = keep.get(SAID, []);
  return rows.length ? h("details", {}, h("summary", { class: "small" }, `What you said lately (${rows.length})`), h("div", { style: "max-height:30vh;overflow:auto" }, rows.map((r) => h("div", { class: "mem-row small" }, h("span", {}, r.text), h("button", { type: "button", class: "link", onclick: () => navigator.clipboard.writeText(r.text) }, "Copy")))),
    h("button", { type: "button", class: "link", onclick: (e) => { keep.set(SAID, []); e.target.closest("details").remove(); } }, "Forget them")) : "";
}

/** The first time: what would be downloaded, and from where. Nothing starts before his click. */
function setup(v) {
  let model = "small", timer = null;
  const box = h("dialog", { class: "dialog", "aria-label": "Speaking and listening" });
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
  box.append(h("h3", {}, "Speaking and listening"),
    h("p", {}, "Your voice is turned into text on this PC. Nothing is sent out and no sound is kept. For that, two things are downloaded once:"),
    h("p", { class: "muted small" }, `1. The program whisper.cpp, under 10 MB, from ${v.from.program}`, h("br"), `2. A listening model, from ${v.from.model}:`),
    ...v.models.map((m) => h("label", { class: "voice-model" }, h("input", { type: "radio", name: "voice", value: m.id, checked: m.id === model, onchange: () => { model = m.id; } }),
      h("span", {}, `${m.mb} MB. ${m.text}${v.here.includes(m.id) ? " (is here)" : ""}`))),
    v.ready && !v.vad ? h("p", { class: "muted small" }, "New: a tiny voice detection (under 1 MB, Silero). It cuts out silence, so fewer wrong words and stray full stops. \"Download\" gets it.") : "", mics(), talk.panel(), aloud.panel(), said(),
    line, h("div", { class: "row" }, go, h("button", { type: "button", class: "btn small", onclick: close }, "Close")));
  document.body.append(box);
  box.addEventListener("cancel", close);
  box.showModal();
  if (v.running) paint(v);
}
