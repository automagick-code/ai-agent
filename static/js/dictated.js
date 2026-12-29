// What he dictated into the message box, until it is sent: the text as he said it is kept beside the cleaned one ("As I said it", one click, and back), the model makes it readable before it goes when he wants that (core/tidy_model.py), and the words the listener was not sure of are marked (doubts.js).
import { api, h, $ } from "./api.js";
import * as doubts from "./doubts.js";

let host = null, line = null, asis = "", clean = "", shown = "", spoken = false, going = null;

export function init(page) {
  host = page;
  doubts.init(page, () => draw());
  $("input").addEventListener("input", () => {
    if (!host.box().trim()) clear();
    draw();
  });
}

export function clear() { asis = clean = shown = ""; spoken = false; doubts.clear(); draw(); }

/** The whole text as he said it, for the next piece; also after he changed something by hand. */
export const own = () => (clean ? "" : asis);

/** r: an answer of /api/voice or /api/voice/again whose text stands in the box now. */
export function take(r) {
  if (r.text || r.asis !== undefined) spoken = true;
  asis = r.asis || ""; clean = ""; shown = r.box;
  if (r.doubts) doubts.take(r.doubts);
  draw();
}

/** One click to his own words, one click back. What he typed meanwhile comes back too. */
function turn() {
  const box = host.box();
  if (clean) { const back = clean; asis = box; clean = ""; host.set(back); } else { clean = box; host.set(asis); }
  draw();
}

function draw() {
  if (!line) $("talkHint").after(line = h("div", { class: "hint left-out" }));
  const has = spoken && host.box().trim() && (clean || (asis && asis.trim() !== host.box().trim()));
  const marks = doubts.links();
  line.replaceChildren(...(marks.length ? ["Not sure of: ", ...marks, "\u2003"] : []), ...(has ? [clean ? "This is what you said, word for word." : "Cleaned up.", h("button", { type: "button", class: "link small", onclick: turn }, clean ? "Clean again" : "As I said it")] : []));
}

/** Before it is sent. null = send it now; a promise = the model still makes it readable, then true = send. A second press on Send does not wait. */
export function before() {
  if (going) { going(false); return null; }
  if (!spoken || clean || !host.box().trim()) return null;
  const box = host.box();
  return new Promise((done) => {
    let over = false;
    const slow = setTimeout(() => !over && host.tell("The model makes it readable. Press Send again to send it as it is."), 300);
    const end = (yes) => { if (over) return; over = true; going = null; clearTimeout(slow); done(yes); };
    going = end;
    api("/api/voice/tidy", { text: box }).then((r) => {
      if (over) return;
      if (host.box() !== box) { host.tell("You changed the text, so it was not sent yet."); return end(false); }
      host.tell(r.why ? `Sent with the light clean-up: ${r.why}.` : "");
      if (r.text && r.text !== box.trim()) { asis ||= box; host.set(r.text); }
      end(true);
    }).catch(() => end(true));
  });
}

/** What goes with the message: {asis}: his own words, to look at in the chat; {note, unsure}: which words are not sure, for the model. */
export function with_(text) {
  const own = clean ? "" : asis;
  return { ...(spoken && own.trim() && own.trim() !== text ? { asis: own.trim() } : {}), ...doubts.note() };
}
/** The same, and it is empty again. */
export function sent(text) { const out = with_(text); clear(); return out; }
