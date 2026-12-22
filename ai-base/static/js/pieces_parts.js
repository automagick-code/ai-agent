// Pieces page: parts both editors use: a field with its example, the inputs table, the bar with Save / Try it, the dry run and the versions.
import { api, h } from "./api.js";
import { labelOf, slug } from "./pieces_logic.js";
import { S, current, draw, drop, newFlow, now, roll, runIt, save } from "./pieces.js";

export const field = (label, example, control, bad = []) => h("label", { class: "pz-field" + (bad.length ? " bad" : "") }, h("b", {}, label), control,
  h("span", { class: "muted small" }, example), bad.map((t) => h("span", { class: "pz-field-bad small" }, t)));
export const typePick = (value, onPick, key, label) => h("select", { "data-k": key, "aria-label": label, onchange: (e) => onPick(e.target.value) },
  Object.entries(S.facts.types).map(([id, t]) => h("option", { value: id, selected: id === value, title: t.about }, t.short)));

/** The named inputs: {slot: {type, about, optional}}. done(new slots, old name, new name). "what" (the words of the request) is kept out of it. */
export function slotsEditor(slots, title, help, done, bad = []) {
  const rows = Object.entries(slots).filter(([k]) => k !== "what"), keep = slots.what ? { what: slots.what } : {};
  const all = (list) => ({ ...keep, ...Object.fromEntries(list) });
  const put = (i, name, spec) => done(all(rows.map((r, n) => (n === i ? [name, spec] : r))), name !== rows[i][0] ? rows[i][0] : "", name);
  const free = () => { for (let n = 1; ; n++) { const k = n > 1 ? `input_${n}` : "input"; if (!(k in slots)) return k; } };
  return h("div", { class: "pz-field" + (bad.length ? " bad" : "") }, h("b", {}, title), h("span", { class: "muted small" }, help),
    rows.map(([slot, spec], i) => h("div", { class: "pz-slot" },
      h("input", { "data-k": `slot${i}:name`, "data-late": "1", value: slot, "aria-label": "Short name of this input", title: "Short name; used as {" + slot + "}", onchange: (e) => {
        const name = slug(e.target.value); if (name && name !== "what" && !(name in slots)) put(i, name, spec); else draw(); } }),
      typePick(spec.type, (type) => put(i, slot, { ...spec, type }), `slot${i}:type`, "What kind of thing"),
      h("input", { class: "wide", "data-k": `slot${i}:about`, "data-late": "1", value: spec.about || "", placeholder: "What is it? For example: the sound file to convert", "aria-label": "What is it", onchange: (e) => put(i, slot, { ...spec, about: e.target.value }) }),
      h("label", { class: "small" }, h("input", { type: "checkbox", "data-k": `slot${i}:opt`, checked: !!spec.optional, onchange: (e) => put(i, slot, { type: spec.type, about: spec.about, ...(e.target.checked ? { optional: true } : {}) }) }), " can be missing"),
      h("button", { type: "button", class: "pz-ico", title: "Take out", "aria-label": `Take out ${slot}`, onclick: () => done(all(rows.filter((_, n) => n !== i)), "", "") }, "✕"))),
    h("div", {}, h("button", { type: "button", class: "btn small", "data-k": "slot:add", onclick: () => done(all([...rows, [free(), { type: "file", about: "" }]]), "", "") }, "＋ Add an input")),
    bad.map((t) => h("span", { class: "pz-field-bad small" }, t)));
}

// ---------- Save, Try it, versions ----------
let ask = "";
export function foot(count) {
  const it = now(), empty = !S.edit && !S.flow.rows.length, card = (S.seen?.card || []).length;
  const state = empty || (!it.dirty && !it.saved) ? "" : count ? `${count} thing${count > 1 ? "s" : ""} to put right, marked above` : card && !S.showAll ? "Fits together. Give it a name and a line about what it does, then save." : card ? "See the red lines above." : it.dirty || !it.saved ? "Ready to save." : "Saved.";
  const box = h("div", { class: "pz-foot" }, h("div", { class: "row" },
    h("button", { type: "button", class: "btn primary", "data-k": "save", disabled: empty || (!it.dirty && !!it.saved), onclick: save }, "Save"),
    h("button", { type: "button", class: "btn", "data-k": "try", disabled: empty, "aria-expanded": String(!!S.tryOut), onclick: () => { S.tryOut = S.tryOut ? null : { steps: null, error: "" }; draw(); document.querySelector(".pz-try")?.scrollIntoView({ block: "nearest" }); } }, "Try it"),
    h("span", { class: "small " + (count ? "pz-warn" : "muted"), role: "status" }, state)));
  return [box, S.tryOut ? tryBox() : "", S.versions && it.saved ? versionsBox(it.saved) : ""];
}

const WHO = { app: ["The app", "app"], model: ["The model", "model"], you: ["You", "you"] };
function tryBox() {
  const t = S.tryOut, words = h("input", { class: "wide", "data-k": "try:words", value: ask, placeholder: "What would you ask for? For example: the prices of 12 TB hard drives", "aria-label": "What would you ask for" });
  const go = async () => {
    ask = words.value;
    try { S.tryOut = { ...(await api("/api/pieces/dry", { card: current(), message: ask })), error: "" }; } catch (e) { S.tryOut = { steps: null, error: e.message }; }
    draw();
  };
  words.oninput = () => { ask = words.value; };
  words.onkeydown = (e) => { if (e.key === "Enter") go(); };
  return h("div", { class: "perm-card pz-try" }, h("h2", {}, "Try it"), h("p", { class: "muted small" }, "First look at the exact steps; nothing is run. Then run it for real in a new chat."),
    h("div", { class: "row" }, words, h("button", { type: "button", class: "btn small", onclick: go }, "Show the steps")),
    t.error ? h("p", { class: "warn" }, t.error) : "",
    t.steps ? [h("p", { class: "small muted" }, "In the chat: ", h("b", {}, t.message)),
      h("ol", { class: "pz-steps" }, t.steps.map((s) => h("li", {}, h("div", {}, h("span", { class: "pz-who w-" + WHO[s.who][1] }, WHO[s.who][0]), " ", s.title),
        h("div", { class: "muted small" }, [[...s.within, s.piece].join(" › "), s.uses.length ? `uses the result of step ${s.uses.join(", ")}` : "", `gives ${s.gives}`].filter(Boolean).join(" · ")),
        s.ways.map((w, i) => h("div", { class: "small pz-way-line" }, i ? "If that fails: " : "Runs: ", h("code", {}, `${w.tool} ${Object.entries(w.args).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(", ")}`),
          w.fixes ? h("span", { class: "muted" }, ` (${w.fixes} known fix${w.fixes > 1 ? "es" : ""})`) : ""))))),
      h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: () => runIt(ask) }, now().dirty || !now().saved ? "Save and run it in a new chat" : "Run it in a new chat"),
        h("span", { class: "muted small" }, "Needs a loaded model. It asks you in the chat when it needs your yes."))] : "");
}

function versionsBox(name) {
  const { card, versions, learned } = S.versions;
  return h("details", { class: "perm-card pz-versions", open: S.oldOpen || null, ontoggle: (e) => { S.oldOpen = e.target.open; } }, h("summary", { "data-k": "versions" }, `Versions (${versions.filter((v) => v.version !== card.version).length + 1})`),
    h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, `Version ${card.version}, now`), card.saved ? ` · ${card.saved}` : "", ` · ${card.about}`)),
    versions.filter((v) => v.version !== card.version).map((v) => h("div", { class: "mem-row small" }, h("span", {}, `Version ${v.version}`, v.saved ? ` · ${v.saved}` : "", ` · ${v.about}`,
      v.do.chain ? h("div", { class: "muted" }, v.do.chain.map((r) => labelOf(r.use)).join(" → ")) : ""), h("button", { type: "button", class: "btn small", onclick: () => roll(name, v.version) }, "Roll back to this"))),
    learned.length ? h("div", { class: "small" }, h("b", {}, "Learned by the app: "), learned.map((l) => `${l.tool} is run with ${JSON.stringify(l.set)}`).join("; ")) : "",
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => drop(name) }, "Take this piece out"), S.edit ? "" : h("button", { type: "button", class: "btn small", onclick: newFlow }, "Start another workflow")));
}
