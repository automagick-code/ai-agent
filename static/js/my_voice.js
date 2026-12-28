// Page Voice, "Other voices" (stay with the one who starts, or only his): get the small model, teach it his voice, try whose voice it hears, how strict it is (core/my_voice.py). The switches below come from core/options.py, group "mine".
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { encode } from "./wav.js";
import { Pieces, open, device } from "./listen.js";
import { head, row, save, st } from "./opts.js";
import { teach } from "./my_voice_teach.js";

const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const day = (at) => new Date(at * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" });
const HELP = "People in the room or the television are left out of what is written down. Usually it stays with the voice that started; nothing has to be taught for that. If you want it to listen to nobody but you, teach it your voice: you read a few lines in different ways. Kept on this PC, locked for your Windows account: no sound, only rows of numbers. "
  + "What it can not do: when the television and you speak in the very same moment, the words can still be mixed. Somebody who sounds much like you can slip through. In very short words there is too little to hear whose voice it is.";

export function myVoice() {
  const box = h("div", { class: "perm-card" }, h("div", { class: "muted small" }, "Looking\u2026"));
  let timer = null, seen = false;
  const act = async (body) => { clearTimeout(timer); try { draw(await api("/api/myvoice", body)); } catch (e) { line.textContent = e.message; } };
  const line = h("div", { class: "row small muted", role: "status" });
  const draw = (s) => {
    clearTimeout(timer);
    line.textContent = s.error || (s.running ? s.text : "");
    seen ||= box.isConnected;
    box.replaceChildren(...(s.here ? voice(s, act, () => act()) : [row("The model that tells voices apart", `Small, runs on the processor. ${s.mb} MB from ${s.from}, once.`, s.running ? button("Stop", () => act({ stop: true })) : button("Get it", () => act({ get: true }), "primary"))]), line);
    if (s.running && (box.isConnected || !seen)) timer = setTimeout(() => act(), 1000);
  };
  act();
  return [head("Other voices", "", HELP), box];
}

function voice(s, act, again) {
  const kinds = s.ways.filter((w) => w.n);
  return [
    row("Your voice", s.taught ? `Known, from ${s.samples} samples.` : "Only needed for \"Only my voice\". Six short lines, about a minute.", h("span", { class: "answer-wrap" }, s.taught ? button("Add a sample", () => teach(["more"], again)) : "", button(s.taught ? "Do all again" : "Teach it my voice", async () => {
      if (s.samples && !await ask("Do all again? The samples there are go first.", "Do all again")) return;
      if (s.samples) await api("/api/myvoice", { forget: "all" });
      teach(null, again);
    }, ""))),
    kinds.length ? h("details", { class: "pad-y" }, h("summary", {}, "What it has of you"), kinds.map((w) => row(w.title, `${w.n} sample${w.n > 1 ? "s" : ""}, ${day(w.at)}`, button("Remove", () => act({ forget: w.id })))),
      row("All of it", "Then everything is written down again, whoever speaks.", button("Forget my voice", async () => await ask("Forget my voice? You can teach it again.") && act({ forget: "all" }))),
      row("The model", "Your samples stay.", button("Remove", async () => await ask("Remove the model? You can get it again.") && act({ drop: true })))) : "",
    strict(), ...(s.taught ? [tryIt()] : [])];
}

function strict() {
  const item = st.data?.groups.flatMap((g) => g.items).find((x) => x.id === "mine.strict");
  if (!item) return "";
  const shown = h("b", {}, String(item.value));
  return row(item.label, item.help, h("span", { class: "answer-wrap" }, h("span", { class: "muted small" }, "Least"), h("input", { type: "range", min: item.min, max: item.max, step: 1, value: item.value, "aria-label": item.label, oninput: (e) => { shown.textContent = e.target.value; }, onchange: (e) => save({ "mine.strict": Number(e.target.value) }) }), h("span", { class: "muted small" }, "Most"), h("span", { class: "num" }, shown)));
}

const SAID = { mine: "You", other: "Somebody else", mixed: "You, and somebody else", unsure: "Too short to be sure", none: "No voice" };
/** Speak, or let somebody else speak: each sentence gets a line. Nothing is written down or kept. */
function tryIt() {
  const list = h("div", { class: "small mine-list", role: "status" }), level = h("i", { style: "width:0" }), bar = h("div", { class: "meter hidden" }, level);
  let end = null;
  const stop = () => { end?.(); end = null; go.textContent = "Start"; bar.classList.add("hidden"); };
  const note = (...what) => { list.prepend(h("div", { class: "mine-line" }, what)); while (list.children.length > 8) list.lastChild.remove(); };
  const heard = async (samples) => {
    try {
      const r = await api("/api/myvoice", { try: encode(samples) }), out = r.parts.filter((p) => !p.mine);
      note(h("b", { class: r.whose === "mine" ? "mine-yes" : r.whose === "other" ? "mine-no" : "" }, SAID[r.whose]), r.whose === "none" ? "" : h("span", { class: "muted" }, ` ${Math.round(r.score * 100)} of 100 alike, you count from ${Math.round(r.need * 100)}`, r.whose === "mixed" ? `. Left out: ${out.map((p) => `second ${p.from} to ${p.to}`).join(", ")}` : ""));
    } catch (e) { note(e.message); }
  };
  const go = button("Start", async () => {
    if (end) return stop();
    try {
      end = await open(device(), new Pieces(heard, (l) => { if (!box.isConnected) return stop(); level.style.width = `${Math.round(l * 100)}%`; }, .7));
      go.textContent = "Stop"; bar.classList.remove("hidden"); list.replaceChildren(h("div", { class: "muted" }, "Say a sentence. Then let somebody else talk, or the television."));
    } catch (e) { list.replaceChildren(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this window: the small icon left of the address." : e.message); }
  });
  const box = h("div", {}, row("Try it", "Each sentence shows whose voice it was. Nothing is kept.", go), bar, list);
  return box;
}
