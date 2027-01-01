// Page Model management, part "Settings and speed": measures which llama-server settings are fastest for one model on this PC (core/speed, web/api_speed.py).
import { api, h } from "./api.js";
import { choose } from "./dialog.js";
import { parentSwitch, readPage } from "./modelpage.js";
import { info } from "./opts.js";
import { showFit, hideFit } from "./saved_fit.js";
import * as tokens from "./tokens.js";

const fits = h("div", {});                             // its own box: a redraw here must not take it away (saved_fit.js)
let box = null, st = null, seen = null, models = null, timer = null, open = 0, tell = "";
const form = { quant: "", ctx: "", kv: "" };

export function showSpeed(where, anew = false) { box = where; tell = ""; if (anew) models = null; refresh(true); }
/** From elsewhere: this model is the one to look at. */
export function pick(key) { form.quant = wanted = key; open = 0; if (box) refresh(); }
export const picked = () => form.quant;
let wanted = "";
export function hideSpeed() { clearTimeout(timer); hideFit(); box = null; }

async function refresh(first) {
  clearTimeout(timer);
  if (!box) return;
  try {
    if (!models) {
      const scan = await api("/api/models"), state = await api("/api/state");
      models = scan.models.flatMap((m) => m.quants.map((q) => ({ key: q.key, label: `${m.name} · ${q.quant}` })));
      form.quant = [wanted, state.server.key, scan.starred, models[0]?.key].find((k) => k && models.some((m) => m.key === k)) || "";
    }
    st = await api("/api/speed?quant=" + encodeURIComponent(form.quant));
    const id = st.running ? st.sid : open || st.sessions[0]?.id;
    seen = id ? await api("/api/speed/view?id=" + id) : null;
    draw();
    if (first) showFit(fits);
  } catch (e) { tell = e.message; draw(); }
  if (box && st?.running) timer = setTimeout(refresh, 3000);
}

const act = (path, body, done) => async () => {
  tell = "";
  try { const r = await api(path, body()); if (done) tell = done(r) || ""; } catch (e) { tell = e.message; }
  open = 0;
  await refresh();
};

function draw() {
  if (!box) return;
  const word = (d) => d.textContent.split(" ")[0], unfolded = [...box.querySelectorAll("details[open]")].map(word);
  box.replaceChildren(h("div", { class: "card-box" }, st?.running ? progress() : starter(), tell ? h("p", { class: "warn" }, tell) : ""),
    seen ? result(seen) : "", older(), fits);
  box.querySelectorAll("details").forEach((d) => { if (unfolded.includes(word(d))) d.open = true; });     // a redraw must not fold a list shut
}

function starter() {
  const pick = h("select", { onchange: (e) => { form.quant = e.target.value; open = 0; refresh(); } },
    (models || []).map((m) => h("option", { value: m.key, selected: m.key === form.quant }, m.label)));
  const ctx = h("input", { class: "size-in", value: form.ctx ? tokens.show(form.ctx) : "", placeholder: "as set now", oninput: (e) => { form.ctx = String(tokens.read(e.target.value) || ""); }, onchange: (e) => { e.target.value = form.ctx ? tokens.show(form.ctx) : ""; } });
  const kv = h("select", { onchange: (e) => { form.kv = e.target.value; } },
    [["", "as set now"], ...(st?.kv || []).map((k) => [k, k])].map(([v, t]) => h("option", { value: v, selected: v === form.kv }, t)));
  const go = (quick) => act("/api/speed/start", () => ({ ...form, quick }));
  return h("div", {}, h("div", {}, h("b", {}, "Find the fastest settings"), info("Begins with the memory-saving start: the experts of a MoE model stay off the graphics card and come onto it as needed, a dense model fills the card as far as it goes. From there it keeps only settings that are clearly faster and do not take much more main memory. Every llama.cpp program that is here is measured too. The model cannot chat meanwhile. "
      + "Nothing changes until you press Use this. The result counts for this model, context and chat memory type.")),
    h("div", { class: "row speed-main" }, pick, h("button", { class: "btn primary", type: "button", disabled: !form.quant, onclick: go(true) }, "Quick test (about 12 minutes)")),
    h("details", {}, h("summary", { class: "muted small" }, "More choices"),
      h("div", { class: "speed-form" }, h("label", { class: "small" }, "Context", ctx), h("label", { class: "small" }, "Chat memory", kv)),
      h("div", { class: "row" },
        h("button", { class: "btn", type: "button", disabled: !form.quant, onclick: go(false) }, "Full test (an hour or more)"),
        h("button", { class: "btn", type: "button", disabled: !form.quant, onclick: (e) => readPage(form.quant, (t) => { tell = t; draw(); }, e.target) }, "Find settings on the model's page")),
      h("div", { class: "row" },
        st?.applied ? h("button", { class: "btn", type: "button", onclick: act("/api/speed/back", () => ({ quant: form.quant }), () => "Your settings from before are back. Load the model again to use them.") }, "Back to before") : "",
        h("button", { class: "btn", type: "button", disabled: !form.quant, onclick: start(form.quant) }, "Back to the memory-saving start"), h("button", { class: "btn", type: "button", onclick: start("") }, "The same for all models")),
      parentSwitch()),
    st?.error ? h("p", { class: "warn" }, "The last test stopped: " + st.error) : "");
}

/** quant "" = all models. Asked first, because it takes away what he placed by hand. */
const start = (quant) => async () => {
  const text = `What you set for memory, graphics card and experts is taken away from ${quant ? "this model" : "all models"}, so the app's memory-saving start counts. Context, chat memory, guessing ahead and answers stay as they are. "Back to before" undoes it.`;
  if (await choose([h("p", {}, text)], [["Cancel", ""], ["Yes", "yes"]]) === "yes") await act("/api/speed/fresh", () => ({ quant }), (r) => ["Done. Load the model again to use it.", ...r.warnings].join(" "))();
};

function progress() {
  const minutes = Math.max(0, Math.round((Date.now() / 1000 - st.since) / 60));
  const done = (seen?.trials || []).filter((t) => t.state !== "running").length;
  return h("div", {}, h("b", {}, `Speed test running: ${done} trials done, ${minutes} min`),
    h("div", { class: "muted small" }, st.stopping ? "Stopping…" : "Now: " + st.now),
    h("div", { class: "row" }, h("button", { class: "btn", type: "button", disabled: st.stopping, onclick: act("/api/speed/cancel", () => ({})) }, "Cancel (keeps the results)")));
}

const num = (x) => x == null ? "–" : x;

const pct = (x) => x == null ? "–" : (x > 0 ? "+" : "") + Math.round(x * 100) + "%";
const DOES = { helps: "helps", nothing: "no real difference", hurts: "makes it slower" };
const KINDS = { think: "thinking", code: "code", chat: "plain text", tool: "tool calls" };

function effects(list) {
  const order = { helps: 0, nothing: 1, hurts: 2 };
  return h("div", {}, h("b", { class: "small" }, "What each setting did"), h("table", { class: "small" },
    h("tr", {}, ["", "", "typical step", "writing", "reading"].map((t) => h("th", {}, t))),
    [...list].sort((a, b) => order[a.does] - order[b.does] || b.turn - a.turn).map((e) => h("tr", {}, h("td", {}, e.label),
      h("td", { style: e.does === "helps" ? "color:var(--accent)" : e.does === "hurts" ? "color:var(--warn)" : "" }, DOES[e.does]), h("td", {}, pct(e.turn)), h("td", {}, pct(e.write)), h("td", {}, pct(e.read))))));
}

function guessing(list) {
  const cell = (g) => h("td", {}, !g ? "–" : g.rate == null ? "no guesses" : `${pct(g.faster)} (${Math.round(g.rate * 100)}% right, needs ${Math.round(g.needs * 100)}%)`);
  return h("div", {}, h("b", { class: "small" }, "Guessing tokens ahead: is it worth it?"),
    h("div", { class: "muted small" }, "It pays only when more guesses are right than needed. The needed share is measured for each type and kind of text; it is not a fixed number."),
    h("table", { class: "small" }, h("tr", {}, ["", ...Object.values(KINDS), "in all"].map((t) => h("th", {}, t))),
      list.map((g) => h("tr", {}, h("td", {}, g.label), Object.keys(KINDS).map((k) => cell(g.kinds[k])), h("td", {}, pct(g.turn))))));
}

/** What counts in one look: the speed before and now, and the button. Everything that was measured stands behind "Details". */
function result(v) {
  const rep = v.report, more = [], idle = !st?.running, best = rep?.best && Object.keys(rep.best).length ? rep.best_result : null;
  if (rep) {
    const row = (name, r) => h("tr", {}, h("td", {}, name), h("td", {}, num(r.write)), h("td", {}, num(r.read)), h("td", {}, r.vram || ""));
    more.push(h("table", { class: "small" }, h("tr", {}, ["", "writes", "reads", "video memory"].map((t) => h("th", {}, t))), row("Before", rep.base_result), best ? row("Best", best) : ""));
    if (rep.kept.length) more.push(h("p", { class: "small" }, `Kept: ${rep.kept.map((k) => k.label + (k.gain == null ? "" : ` (+${Math.round(k.gain * 100)}%)`)).join(", ")}.`));
    if (rep.effects?.length) more.push(effects(rep.effects));
    if (rep.guessing?.length) more.push(guessing(rep.guessing));
    more.push(...rep.advice.map((t) => h("p", { class: "small" }, t)), ...rep.notes.map((t) => h("p", { class: "muted small" }, t)));
  }
  const bad = v.trials.filter((t) => t.why && t.kind !== "probe");
  if (bad.length) more.push(h("details", {}, h("summary", { class: "muted small" }, `Failed (${bad.length})`), bad.map((t) => h("div", { class: "muted small" }, `${t.label}: ${t.why}`))));
  more.push(h("details", {}, h("summary", { class: "muted small" }, `All trials (${v.trials.length})`), v.trials.map((t) => h("div", { class: "muted small" }, `${t.label}: ` + (t.write ? `writes ${t.write}, reads ${t.read}` + (t.pass_rate == null ? "" : `, ${Math.round(t.pass_rate * 100)}% of guesses right`) : t.why || (t.state === "running" ? "running" : "fits"))))));
  const tile = (label, x, unit, was) => h("div", { class: "speed-tile" }, h("div", { class: "muted small" }, label), h("b", {}, num(x)), h("span", { class: "muted small" }, ` ${unit}`), was && was !== x ? h("div", { class: "muted small" }, `before: ${was}`) : "");
  const top = best || rep?.base_result;
  return h("div", { class: "card-box" }, h("div", { class: "muted small" }, `${v.mode === "quick" ? "Quick test" : "Full test"} of ${v.created} \u00b7 context ${v.ctx ? tokens.show(v.ctx) : "auto"}${v.state === "done" ? "" : ` \u00b7 ${v.state}`}`),
    v.state === "old" ? h("p", { class: "warn" }, "An older test, made for speed alone. It no longer counts: start a new one.") : "",
    top ? h("div", { class: "speed-tiles" }, tile("Writes", top.write, "tokens/s", best && rep.base_result.write), tile("Reads", top.read, "tokens/s", best && rep.base_result.read)) : "",
    rep ? h("p", {}, v.headline) : "",
    h("div", { class: "row" },
      idle && v.state === "done" && rep?.works ? h("button", { class: "btn primary", type: "button", disabled: v.applied === v.id, onclick: act("/api/speed/use", () => ({ id: v.id }), (r) => ["Saved. Load the model again to use it.", ...r.warnings].join(" ")) }, v.applied === v.id ? "In use" : best ? "Use this" : rep.lean ? "Use the start" : "Use plain auto") : "",
      idle && v.state === "paused" ? h("button", { class: "btn primary", type: "button", onclick: act("/api/speed/resume", () => ({ id: v.id })) }, "Resume") : ""),
    h("details", { class: "speed-more" }, h("summary", { class: "muted small" }, "Details"), more));
}

function older() {
  if (!st || st.running || st.sessions.length < 2) return "";
  return h("details", {}, h("summary", { class: "muted small" }, "Earlier tests of this model"), st.sessions.map((s) => h("button", { class: "link", type: "button", style: "display:block",
    onclick: () => { open = s.id; refresh(); } }, `${s.created} · ${s.mode} · context ${s.ctx || "auto"} · ${s.kv} · ${s.headline || s.state}`)));
}
