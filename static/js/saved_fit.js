// Speed test, last box: saved settings that the llama.cpp of a model does not take (core/saved_fit.py). Each line says which setting of which model, and offers what helps, in place.
import { api, h } from "./api.js";
import { choose } from "./dialog.js";
import { toggle, row } from "./opts.js";

let box = null, st = null, said = "", timer = null;

export async function showFit(where) {
  box = where;
  try { st = await api("/api/speed/flags"); } catch { st = null; }
  draw();
}
export function hideFit() { clearTimeout(timer); box = null; }

const run = (work, text = "") => async () => { said = ""; try { await work(); said = text; } catch (e) { said = e.message; } if (box) await showFit(box); };

async function drop(r) {
  const all = r.key === "" || r.key === "_all", what = Array.isArray(r.id) ? r.id.filter((x) => x != null).join(" ") : r.label;
  if (await choose([h("p", {}, "Take ", h("b", {}, what), ` away from ${all ? "the settings for all models" : r.model}?`), h("p", { class: "muted small" }, "llama.cpp's own default counts then. Nothing else is changed.")], [["Cancel", ""], ["Take it away", "yes"]]) !== "yes") return;
  await run(() => api("/api/speed/flags/drop", { bucket: r.bucket, key: r.key, id: r.id }), "Taken away. It counts from the next time the model is loaded.")();
}

/** The newest version comes beside the others; what it does meanwhile stands in the line below. */
async function newest() {
  try { await api("/api/llama/get", { source: "official" }); } catch (e) { said = e.message; return draw(); }
  const look = async () => {
    if (!box) return;
    try { const g = await api("/api/llama"); said = g.running ? g.text || "Working" : g.error || g.done; if (g.running) timer = setTimeout(look, 1500); else return showFit(box); } catch (e) { said = e.message; }
    draw();
  };
  look();
}

const btn = (text, onclick) => h("button", { class: "btn small", type: "button", onclick }, text);
function line(r) {
  const all = r.key === "" || r.key === "_all", what = Array.isArray(r.id) ? r.id[0] : r.label;
  const help = r.runs ? `Solved: ${all ? "models on Automatic run" : "it runs"} with ${r.runs} by itself.` : r.use && all ? `${r.use.name} on this PC takes it: make it the usual one above, or choose it for one model.` : "";
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, `${what} · ${r.model}`), h("div", { class: "muted small" }, r.why + "."), help ? h("div", { class: "small" }, help) : ""),
    h("span", { class: "answer-wrap" }, r.use && !all && !r.runs ? btn(`Use ${r.use.name} for this model`, run(() => api("/api/engine", { quant: r.key, exe: r.use.exe }), `${r.model} runs with ${r.use.name} from the next time it is loaded.`)) : "",
      r.runs || r.use ? "" : btn("Get the newest", newest), r.id ? btn("Take the setting away", () => drop(r)) : ""));
}

function draw() {
  if (!box) return;
  if (!st) return box.replaceChildren();
  box.replaceChildren(h("div", { class: "card-box" }, h("div", { class: st.saved.length ? "warn" : "small" }, (st.new ? "llama.cpp was changed. " : "") + st.text), said ? h("p", { class: "small" }, said) : "", st.rows.map(line),
    row("Choose a fitting llama.cpp by itself", "When a model has a setting that the usual llama.cpp does not take, and another version on this PC takes it, the model is loaded with that one. Off: the usual one is always taken, and the model may refuse to load. A version you chose for a model always counts.", toggle(st.fit, (v) => run(() => api("/api/llama/tidy", { fit: v }))(), "Choose a fitting llama.cpp by itself")),
    st.catalog.length ? h("details", {}, h("summary", { class: "muted small" }, `Settings of this app that it does not take (${st.catalog.length}); you do not use them`), st.catalog.map((x) => h("div", { class: "muted small" }, x))) : ""));
}
