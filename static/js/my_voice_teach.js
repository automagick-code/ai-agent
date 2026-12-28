// Teaching it his voice: he reads short lines in different ways, seven seconds each. The sound goes to core/my_voice.py on this PC and is not kept, only what it is like.
import { api, h } from "./api.js";
import { encode, loudness, RATE } from "./wav.js";
import { open, device } from "./listen.js";

const LONG = 7;                                       // seconds of one recording
const LINES = {
  normal: ["As you always speak", "This is how I talk on an ordinary day. I sit at my desk, I have a cup of coffee, and I tell the computer what I would like to have done."],
  quiet: ["Quietly, as if somebody sleeps next door", "It is late in the evening and the house is asleep. I speak softly now, but I still want every word of this to be written down."],
  louder: ["Loudly, as if the room is noisy", "Hello! Can you hear me over there? The window is open and there is a lot of noise outside, so I have to speak up a bit!"],
  higher: ["Higher, as if something great has happened", "Really? That is wonderful news! I can not believe it worked the first time! Show me everything, I want to see all of it!"],
  lower: ["Lower and slower, as if you are tired", "It was a long day and I am rather tired. Let us go through the list once more, slowly, and leave the rest of it for tomorrow."],
  far: ["From farther away: lean back or stand up", "Now I am farther away from the microphone. I walk through the room while I talk, and I look for the book I was reading yesterday."],
  more: ["As you sound now: a cold, a new microphone, another room", "This is one more sample of my voice. I read this line the way I sound today, so that you know me tomorrow as well as you do now."],
};

/** ways: which lines, null = the six of the beginning. done() when the window closes. */
export function teach(ways, done) {
  const list = ways || ["normal", "quiet", "louder", "higher", "lower", "far"];
  let at = 0, end = null, last = "";
  const title = h("h3", {}), how = h("p", { class: "muted" }), text = h("p", { class: "mine-read" }), level = h("i", { style: "width:0" }), line = h("div", { class: "small muted", role: "status" });
  const box = h("dialog", { class: "dialog small-dialog", "aria-label": "Teach it my voice" });
  const close = () => { end?.(); end = null; box.close(); box.remove(); done(); };
  const go = h("button", { type: "button", class: "btn small primary", onclick: () => record() });
  const skip = h("button", { type: "button", class: "btn small", onclick: () => next("") }, "Skip this one");
  const show = () => {
    const [way, words] = LINES[list[at]];
    title.textContent = list.length > 1 ? `Line ${at + 1} of ${list.length}` : "One more sample"; how.textContent = way; text.textContent = words;
    go.textContent = "Record"; go.disabled = skip.disabled = false; level.style.width = 0; line.textContent = last;
    skip.classList.toggle("hidden", list.length < 2);
  };
  const next = (said) => { last = said; at += 1; if (at < list.length) return show(); how.textContent = text.textContent = ""; title.textContent = "Done"; line.textContent = `${said} Try it on the page, and switch it on there.`.trim(); go.textContent = "Close"; go.disabled = false; go.onclick = close; skip.classList.add("hidden"); };

  async function record() {
    const parts = []; let n = 0;
    go.disabled = skip.disabled = true; line.textContent = "Read it now.";
    try {
      end = await open(device(), { take: (s) => {
        parts.push(s); n += s.length;
        level.style.width = `${Math.min(100, n / RATE / LONG * 100)}%`; level.style.opacity = .45 + Math.min(.55, loudness(s) * 6);
        if (n >= LONG * RATE && end) { end(); end = null; keep(parts, n); }
      } });
    } catch (e) { show(); line.textContent = e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address." : e.message; }
  }
  async function keep(parts, n) {
    const all = new Float32Array(n); let i = 0;
    for (const p of parts) { all.set(p, i); i += p.length; }
    line.textContent = "Listening to it";
    try {
      const r = await api("/api/myvoice", { learn: encode(all), way: list[at] });
      next(r.odd ? "Kept, but that sounded unlike the ones before. Was somebody else talking? Then remove it under \"What it has of you\"." : "Good.");
    } catch (e) { show(); line.textContent = e.message; }
  }
  box.append(title, how, text, h("div", { class: "meter" }, level), line, h("div", { class: "row ask-buttons" }, h("button", { type: "button", class: "btn small", onclick: close }, "Cancel"), skip, go));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  show();
  box.showModal();
}
