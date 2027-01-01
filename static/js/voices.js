// Page Voice: the voices that read aloud and the models that listen: what is here, get, try, use, remove (web/api_voice.py). Everything stays on this PC.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import * as aloud from "./aloud.js";
import { settingRow, st } from "./opts.js";

const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const row = (title, help, ...right) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, title), h("div", { class: "muted small" }, help)), h("span", { class: "answer-wrap" }, right.flat()));

/** One list with a line for a running download. draw(state) gives the rows; read() asks the server. */
function list(read, draw) {
  const box = h("div", { class: "perm-card" }, h("div", { class: "muted small" }, "Looking\u2026")), line = h("div", { class: "row small", role: "status" });
  let timer = null;
  const show = (s) => {
    clearTimeout(timer);
    line.replaceChildren(h("span", { class: s.error ? "warn" : "muted" }, s.error || s.text || ""), s.running ? button("Stop", () => act(s.kind === "say" ? "/api/say" : "/api/voice/get", { stop: true })) : "");
    box.replaceChildren(...draw(s, act), s.running || s.error ? line : "");
    if (s.running && !box.isConnected && timer !== null) return;
    if (s.running) timer = setTimeout(again, 1000);
  };
  const again = async () => { if (timer !== null && !box.isConnected) return; try { show(await read()); } catch (e) { line.textContent = e.message; box.append(line); } };
  const act = async (path, body) => { try { await api(path, body); } catch (e) { line.replaceChildren(h("span", { class: "warn" }, e.message)); box.append(line); return; } again(); };
  again();
  return box;
}

const HELLO = "Hello. This is how I sound when I read an answer to you.";

export function speakers() {
  const use = (id) => { aloud.change({ voice: id }); aloud.read(HELLO); };
  return list(async () => ({ ...await api("/api/say"), kind: "say" }), (s, act) => {
    aloud.setOwn(s.voices);
    return [...s.voices.map((v) => row(v.title, v.about, v.here ? [
      ...(v.speakers.length > 1 ? [h("select", { "aria-label": `Voices of ${v.title}`, onchange: (e) => use(`own:${v.id}:${e.target.value}`) }, h("option", { value: "" }, "Pick and listen\u2026"), v.speakers.map((n, i) => h("option", { value: i, selected: aloud.settings().voice === `own:${v.id}:${i}` }, n)))]
        : [button(aloud.settings().voice === `own:${v.id}:0` ? "In use" : "Use and listen", () => { use(`own:${v.id}:0`); act("/api/say", { stop: true }); })]),
      button("Remove", async () => await ask(`Remove ${v.title}? You can get it again.`) && act("/api/say", { remove: v.id }))]
      : [h("span", { class: "muted small" }, `${v.mb} MB`), button("Get it", () => act("/api/say", { get: v.id }), "primary")])),
    row("Listen before you get one", "The makers' page has samples of Kokoro.", h("a", { class: "btn small", href: s.listen, target: "_blank", rel: "noreferrer" }, "Open the page")),
    row("Voices of Windows", "Free ones too. In Windows: Add voices.", button("Open Windows' page", () => act("/api/say", { windows: true })))];
  });
}

export function listeners() {
  return list(() => api("/api/voice"), (s, act) => [
    ...s.models.map((m) => { const here = s.here.includes(m.id), used = s.model === m.id || !s.here.includes(s.model) && s.here[0] === m.id; return row(m.title, m.text, h("span", { class: "muted small" }, `${m.mb} MB`),
      here ? [used ? h("b", { class: "small" }, "In use") : button("Use", () => act("/api/tools", { set: { "voice.model": m.id } })), used ? "" : button("Remove", async () => await ask(`Remove ${m.title}? You can get it again.`) && act("/api/voice/drop", { model: m.id }))]
        : button("Get it", () => act("/api/voice/get", { model: m.id }), "primary")); }),
    h("details", { class: "pad-y" }, h("summary", {}, "One that is not in this list"), h("ol", { class: "small" }, h("li", {}, "Open ", h("a", { href: "https://huggingface.co/models?search=whisper%20ggml", target: "_blank", rel: "noreferrer" }, "Hugging Face, searched for \"whisper ggml\""), " and get a file whose name begins with ggml and ends in .bin."),
      h("li", {}, "Put it into the app's folder ", h("code", {}, "runtime\\voice"), "."), h("li", {}, "Write the file's name here. Empty = the one that is in use above.")),
      ...(st.data ? [settingRow(st.data.groups.flatMap((g) => g.items).find((x) => x.id === "voice.file"))] : [])),
    ...(st.data ? [settingRow(st.data.groups.flatMap((g) => g.items).find((x) => x.id === "voice.second"))] : []),
  ]);
}
