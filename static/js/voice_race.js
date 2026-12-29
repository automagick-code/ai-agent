// Page Voice, "Which one is best for my voice?": he reads a few lines, every listening model on this PC writes them down, and he sees seconds and wrong words (core/voice_race.py). Nothing is downloaded, and the recordings only stay when he wants that.
import { api, h } from "./api.js";
import { encode, loudness } from "./wav.js";
import { open, device } from "./listen.js";
import { ask } from "./dialog.js";
import { head, row, save, st, toggle } from "./opts.js";

const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const HELP = "You read a few lines aloud. Then every listening model that is on this PC writes them down, and you see how long each one took for a sentence and how many words it got wrong. So you know whether a bigger one is worth the wait. It only tries what is here already: to compare another one, get it in the list above first. "
  + "All of it runs on the processor and in normal memory: on a card that the chat model fills already, a listening model would push the chat model out. The usual choice for a PC like this: Small for the words you see at once, and Large Turbo for the second listening when it does better here and the wait is all right for you.";
const now = (id) => st.data?.groups.flatMap((g) => g.items).find((x) => x.id === id)?.value;

export function voiceRace() {
  const box = h("div", { class: "perm-card" }, h("div", { class: "muted small" }, "Looking\u2026")), line = h("div", { class: "row small", role: "status" });
  let timer = null, seen = false;
  const act = async (body) => { clearTimeout(timer); try { draw(await api("/api/voice/race", body)); } catch (e) { line.replaceChildren(h("span", { class: "warn" }, e.message)); box.append(line); } };
  const draw = (s) => {
    clearTimeout(timer); seen ||= box.isConnected;
    line.replaceChildren(h("span", { class: s.error ? "warn" : "muted" }, s.error || s.text || ""), s.running ? button("Stop", () => act({ stop: true })) : "");
    const text = s.here.length > 1 ? `${s.here.length} models are here. ${s.lines.length} lines to read, about two minutes.` : s.here.length ? "Only one model is here. Get a second one above to compare." : "Get a listening model above first.";
    box.replaceChildren(row("Read a few lines", text, h("span", { class: "answer-wrap" }, s.kept && !s.running ? button("Use my recordings", () => act({ again: true })) : "", s.here.length && !s.running ? button(s.rows.length ? "Read again" : "Start", () => read(s.lines, act), s.rows.length ? "" : "primary") : "")),
      ...(s.running || s.error ? [line] : []), ...s.rows.map((r) => result(r, s, async (set) => { await save(set); act(); })),
      s.kept ? row("Your recordings", `${s.kept} lines, kept on this PC for the next comparison.`, button("Remove", async () => await ask("Remove the recordings? The results stay.", "Remove") && act({ forget: true }))) : "");
    if (s.running && (box.isConnected || !seen)) timer = setTimeout(() => act(), 1000);
  };
  act();
  return [head("Which one is best for my voice?", "", HELP), box];
}

function result(r, s, choose) {
  if (r.error) return row(r.title, r.error, "");
  const quick = now("voice.model"), second = now("voice.second"), here = s.here.includes(r.id), can = ["medium", "best", "turbo8", "large"].includes(r.id);
  const text = h("span", {}, `${r.seconds} seconds for a sentence, ${r.wrong} of ${r.of} words wrong (${Math.round(r.rate)} in 100).`, r.id === s.best ? " The quickest of those that hear you best." : "");
  const line = row(r.title, text, h("span", { class: "answer-wrap" }, r.id === s.best ? h("b", { class: "small mine-yes" }, "Best for you") : "", !here ? "" : quick === r.id ? h("b", { class: "small" }, "In use") : button("Use", () => choose({ "voice.model": r.id })),
    !here || !can || quick === r.id ? "" : second === r.id ? button("Not for the second listening", () => choose({ "voice.second": "same" })) : button("For the second listening", () => choose({ "voice.second": r.id }))));
  if (r.miss.length) line.querySelector(".perm-text").append(h("details", { class: "small muted" }, h("summary", {}, "What it got wrong"), r.miss.map((m) => h("div", {}, m))));
  return line;
}

/** Line after line: Record, read, Done. */
function read(lines, act) {
  const got = []; let at = 0, end = null, keep = false, parts = [];
  const title = h("h3", {}), text = h("p", { class: "mine-read" }), level = h("i", { style: "width:0" }), line = h("div", { class: "small muted", role: "status" });
  const box = h("dialog", { class: "dialog small-dialog", "aria-label": "Which one is best for my voice?" });
  const close = () => { end?.(); end = null; box.close(); box.remove(); };
  const go = h("button", { type: "button", class: "btn small primary", onclick: () => (end ? done() : record()) }), back = button("Once more", () => { got.pop(); at -= 1; show("Read it once more."); });
  const show = (said = "") => { title.textContent = `Line ${at + 1} of ${lines.length}`; text.textContent = lines[at]; go.textContent = "Record"; back.classList.toggle("hidden", !got.length); level.style.width = 0; line.textContent = said || "Read it as you always talk. What stands in ( ) is not read."; };
  async function record() {
    parts = [];
    try { end = await open(device(), { take: (s) => { parts.push(s); level.style.width = `${Math.min(100, loudness(s) * 800)}%`; if (parts.reduce((n, p) => n + p.length, 0) > 16000 * 40) done(); } }); } catch (e) { return show(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address." : e.message); }
    go.textContent = "Done"; back.classList.add("hidden"); line.textContent = "Listening. Click Done when you have read it.";
  }
  function done() {
    end?.(); end = null;
    const all = new Float32Array(parts.reduce((n, p) => n + p.length, 0)); let i = 0;
    for (const p of parts) { all.set(p, i); i += p.length; }
    let loud = 0; for (let k = 0; k < all.length; k += 1600) loud = Math.max(loud, loudness(all, k, Math.min(all.length, k + 1600)));
    if (all.length < 16000 || loud < .004) return show("Nothing was heard. Is it the right microphone?");
    got.push({ text: lines[at], sound: encode(all) }); at += 1;
    if (at < lines.length) return show("Good. The next one.");
    title.textContent = "That was all"; text.textContent = ""; line.textContent = ""; level.style.width = 0; back.classList.remove("hidden");
    text.append(row("Keep the recordings", "Then you need not read again when you try another model. They stay on this PC.", toggle(false, (v) => { keep = v; }, "Keep the recordings")));
    go.textContent = "Compare"; go.onclick = () => { close(); act({ sounds: got, keep }); };
    back.classList.add("hidden");
  }
  box.append(title, text, h("div", { class: "meter" }, level), line, h("div", { class: "row ask-buttons" }, button("Cancel", close), back, go));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  show();
  box.showModal();
}
