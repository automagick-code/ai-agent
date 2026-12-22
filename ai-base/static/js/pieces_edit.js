// Pieces page, middle: one piece that runs a tool (ways, how the app sees that it worked, fixes, backups) or that is one step for the model.
import { h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, changed, closeEditor, draw, typed } from "./pieces.js";
import { field, foot, slotsEditor, typePick } from "./pieces_parts.js";

const FAIL = [["ask", "Work out a fix, then ask me"], ["next", "Go on with the next piece"], ["repair", "Repair it and check again"], ["stop", "Stop and tell me"]];
const PLAIN = new Map();                              // "0:has" -> true when the user wants to write a real pattern

export function drawEditor(note) {
  const e = S.edit, card = e.card, kind = "tool" in card.do ? "tool" : "step" in card.do ? "step" : "app";
  const bad = (id, way) => (S.seen?.card || []).filter((p) => p.field === id && (way == null || p.way === way) && (S.showAll || e.saved || (id === "name" ? e.shown : id === "about" ? card.about : !(id === "way" && !e.dirty)))).map((p) => p.text);
  const rest = (S.seen?.card || []).filter((p) => p.field === "" || (p.field === "title" && kind !== "step")).map((p) => p.text), hidden = (S.seen?.card || []).filter((p) => p.field !== "name" && p.field !== "about");
  const text = (key, value, on, more = {}) => h("input", { "data-k": key, value, oninput: (x) => { on(x.target.value); typed(); }, ...more });
  return [h("div", { class: "page-head" }, h("h1", {}, e.saved ? L.labelOf(e.saved) : kind === "tool" ? "A piece that runs a program" : "A piece that the model does"), h("button", { type: "button", class: "btn small", onclick: closeEditor }, S.flow.rows.length ? "← Back to the workflow" : "← Close")),
    h("p", { class: "muted small" }, kind === "tool" ? "The app runs the tool itself, checks that it worked, and tries the next way when it did not." : kind === "step" ? "The model does this step, with only the tools that belong to it." : "The app does this one with its own code. You can change its name, its text and what happens when it fails."),
    kind === "tool" && !e.saved ? h("p", { class: "muted small" }, "Easier: type in the chat what you need, for example \"Make a tool for yourself that turns sound files into mp3\". The model then does all of this for you.") : "",
    note, h("div", { class: "perm-card" },
      e.saved ? "" : field("Name", "For example: Convert audio", text("name", e.shown ?? L.labelOf(card.name), (v) => { e.shown = v; if (!e.replace) card.name = L.slug(v); }, { maxlength: "60", disabled: !!e.replace }), bad("name")),
      e.of && !e.saved ? h("label", { class: "small pz-check" }, h("input", { type: "checkbox", "data-k": "replace", checked: !!e.replace, onchange: (x) => { e.replace = x.target.checked; card.name = e.replace ? e.of : L.slug(e.shown ?? "my_" + e.of); changed(); } }),
        ` Use mine everywhere instead of "${L.labelOf(e.of)}", also when the app picks the pieces itself. Taking it out later brings the old one back.`) : "",
      field("What it does, in one line", "The model reads this when it picks pieces. For example: Turns a sound file into mp3.", text("about", card.about, (v) => { card.about = v; }, { maxlength: "300" }), bad("about"))),
    h("div", { class: "perm-card" },
      slotsEditor(card.in, "What it needs", kind === "step" ? "Things from pieces before it. The words for this use always come along as {what}." : "Things from pieces before it, or that the model fills in from the request. Use them below as {name}; {what} is the words for this use.",
        (slots, was, name) => { card.in = slots; if (was && name) card.do = L.renameBlank(card.do, was, name); changed(); }, bad("in")),
      field("What it gives", `The pieces after it can use this. Now: ${S.facts.types[card.out]?.about || ""}.`, typePick(card.out, (v) => { card.out = v; changed(); }, "out", "What it gives"), bad("out"))),
    kind === "tool" ? waysBox(card, bad) : kind === "step" ? stepBox(card, bad, text) : "",
    h("div", { class: "perm-card" },
      field("When it fails", kind === "tool" ? "This counts after every way below has been tried." : "For example, a check that fails: repair it and check again.", h("select", { "data-k": "fail", onchange: (x) => { card.fail = x.target.value; changed(); } }, FAIL.map(([id, t]) => h("option", { value: id, selected: id === (card.fail || "next") }, t)))),
      h("label", { class: "small pz-check" }, h("input", { type: "checkbox", "data-k": "careful", checked: !!card.careful, onchange: (x) => { if (x.target.checked) card.careful = true; else delete card.careful; changed(); } }),
        " This can do harm or cost money: ask for my yes before it")),
    rest.length ? h("div", { class: "pz-bad small" }, rest.join(" ")) : "", foot(e.dirty || e.saved || S.showAll ? hidden.length : 0)];
}

// ---------- a step for the model ----------
function stepBox(card, bad, text) {
  const known = { what: 1, ...card.in };
  const put = (v) => { card.do.title = v; if (v.includes("{what}")) card.in = { what: { type: "text", about: "what exactly, in words" }, ...card.in }; else delete card.in.what; };
  return h("div", { class: "perm-card" },
    field("What kind of step", "It decides which tools the model gets for it.", h("select", { "data-k": "kind", onchange: (x) => { card.do.step = x.target.value; changed(); } }, S.facts.kinds.map(([id, t]) => h("option", { value: id, selected: id === card.do.step }, t)))),
    field("What the model is told", "For example: Find in the files: {what}. A {blank} is filled in when it runs.", text("title", card.do.title || "", put, { maxlength: "390" }), bad("title")),
    chips(Object.keys(known), "title"));
}
/** Buttons that put a {blank} where the cursor was in the field with this key. */
const chips = (names, key) => (names.length ? h("div", { class: "pz-chips small" }, h("span", { class: "muted" }, "Put in:"), names.map((n) => h("button", { type: "button", class: "chip", onclick: () => {
  const el = document.querySelector(`[data-k="${CSS.escape(key)}"]`);
  if (!el) return;
  const at = el.selectionStart ?? el.value.length;
  el.value = `${el.value.slice(0, at)}{${n}}${el.value.slice(el.selectionEnd ?? at)}`;
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.focus();
  el.setSelectionRange?.(at + n.length + 2, at + n.length + 2);
} }, `{${n}}`))) : "");

// ---------- the ways of a tool ----------
const LABEL = { command: "The command", cwd: "In which folder", seconds: "Time limit in seconds", path: "Path", content: "The text of the file", query: "What to search for", url: "Web address", text: "Text", name: "Name", old_text: "Text to replace", new_text: "New text",
  env: "Settings for the program", background: "Keep it running in the background", files: "Only these files" };
const HINT = { command: "For example: ffmpeg -i \"{file}\" \"{file}.mp3\"", cwd: "Leave empty for the project's folder", seconds: "For example: 600", url: "For example: https://example.com/{page}", files: "For example: *.py,*.js", array: "One per line", object: "One per line, as NAME=value", query: "For example: price of {thing}" };

function waysBox(card, bad) {
  const ways = card.do.tool, list = ways.map(L.openWay);
  const put = (i, m, wait) => { ways[i] = L.closeWay(m); if (JSON.stringify(ways).includes("{what}")) card.in = { what: { type: "text", about: "what exactly, in words" }, ...card.in }; if (wait) typed(); else changed(); };
  return [ways.map((_, i) => wayBox(card, list[i], i, ways, (m, wait) => put(i, m, wait), bad("way", i + 1))),
    h("div", {}, h("button", { type: "button", class: "btn small", "data-k": "way:add", onclick: () => { ways.push({ tool: "run_command", args: {}, ok: {} }); changed(); } }, "＋ Add a backup way"), h("span", { class: "muted small" }, "  Tried when the ways above it did not work."))];
}

function wayBox(card, m, i, ways, put, bad) {
  const tool = S.tools.find((t) => t.name === m.name && t.own === m.own), names = ["what", ...Object.keys(card.in).filter((n) => n !== "what")], key = (x) => `way${i}:${x}`;
  const args = tool ? [...tool.args] : [];
  for (const k of Object.keys(m.args)) if (!args.some((a) => a.name === k)) args.push({ name: k, type: "string" });
  const main = args.filter((a) => tool?.need.includes(a.name) || k2(m, a) || ["path", "text"].includes(a.name) && !tool?.need.length), extra = args.filter((a) => !main.includes(a));
  const input = (a) => {
    const on = (e) => { m.args = { ...m.args, [a.name]: L.toArg(a.type, e.target.value) }; put(m, true); };
    const value = L.fromArg(m.args[a.name]), k = key("arg:" + a.name);
    const el = a.type === "boolean" ? h("select", { "data-k": k, onchange: on }, [["", "not set"], ["true", "yes"], ["false", "no"]].map(([v, t]) => h("option", { value: v, selected: v === value }, t)))
      : h(["command", "content", "code"].includes(a.name) || ["array", "object"].includes(a.type) ? "textarea" : "input", { "data-k": k, rows: "2", oninput: on, spellcheck: "false" });
    if (a.type !== "boolean") el.value = value;
    return h("div", {}, field(LABEL[a.name] || L.labelOf(a.name), HINT[a.name] || HINT[a.type] || (tool?.need.includes(a.name) ? "Needed" : "Can stay empty"), el), a.type === "boolean" ? "" : chips(names, k));
  };
  const swap = (a, b) => { [ways[a], ways[b]] = [ways[b], ways[a]]; changed(); };
  const own = S.tools.filter((t) => t.own), option = (t) => h("option", { value: (t.own ? "own:" : "app:") + t.name, selected: t === tool, title: t.about }, t.own ? t.name : L.labelOf(t.name));
  return h("div", { class: "perm-card pz-way" + (bad.length ? " bad" : "") }, h("div", { class: "page-head" }, h("h2", {}, i ? `Backup way ${i}` : "How it does it"),
    ways.length > 1 ? h("span", {}, h("button", { type: "button", class: "pz-ico", title: "Try this one earlier", "aria-label": `Try way ${i + 1} earlier`, "data-k": key("up"), disabled: i === 0, onclick: () => swap(i, i - 1) }, "↑"),
      h("button", { type: "button", class: "pz-ico", title: "Try this one later", "aria-label": `Try way ${i + 1} later`, "data-k": key("down"), disabled: i === ways.length - 1, onclick: () => swap(i, i + 1) }, "↓"),
      h("button", { type: "button", class: "pz-ico", title: "Take this way out", "aria-label": `Take way ${i + 1} out`, onclick: () => { ways.splice(i, 1); changed(); } }, "✕")) : ""),
  field("Tool", (tool?.about || "This tool is not there any more. Pick another.").slice(0, 160), h("select", { "data-k": key("tool"), onchange: (e) => { const [where, ...n] = e.target.value.split(":"); const next = S.tools.find((t) => t.name === n.join(":") && t.own === (where === "own"));
    m.name = next.name; m.own = next.own; delete m.types; m.args = Object.fromEntries(Object.entries(m.args).filter(([k]) => next.args.some((a) => a.name === k))); m.fixes = m.fixes.filter((f) => f.pairs.every(([k]) => next.args.some((a) => a.name === k))); put(m); } },
  tool ? "" : h("option", { value: "", selected: true }, m.name || "Pick a tool"), h("optgroup", { label: "The app's tools" }, S.tools.filter((t) => !t.own).map(option)), own.length ? h("optgroup", { label: "Your own tools" }, own.map(option)) : "")),
  main.map(input), extra.length ? h("details", { class: "pz-extra", open: S["x" + i] || null, ontoggle: (e) => { S["x" + i] = e.target.open; } }, h("summary", { class: "small", "data-k": key("extra") }, `More settings of this tool (${extra.length})`), extra.map(input)) : "",
  h("h2", {}, "How the app sees that it worked"), h("span", { class: "muted small" }, "Fill in at least one. Several words: one per line, any of them counts."),
  sign(m, i, "has", "The answer has these words", "For example: Converted", put), sign(m, i, "not", "It failed when the answer has these words", "For example: No such file", put),
  field("This file must be there afterwards", "For example: {file}.mp3", h("input", { "data-k": key("ok:file"), value: m.ok.file || "", oninput: (e) => { m.ok = { ...m.ok, file: e.target.value }; put(m, true); } })), chips(names, key("ok:file")),
  h("h2", {}, "Known fixes"), h("span", { class: "muted small" }, "When the error says this, change that and try again. A fix that helped is remembered."), fixes(m, i, args, put),
  bad.map((t) => h("div", { class: "pz-field-bad small" }, t)));
}
const k2 = (m, a) => a.name in m.args;

/** Words, one per line; or a real pattern for who knows them. */
function sign(m, i, id, label, example, put) {
  const key = `${i}:${id}`, plain = L.toPlain(m.ok[id]), expert = PLAIN.get(key) ?? plain === null;
  const el = h("textarea", { rows: "1", "data-k": `way${i}:ok:${id}`, spellcheck: "false", oninput: (e) => { m.ok = { ...m.ok, [id]: expert ? e.target.value : L.toPattern(e.target.value) }; put(m, true); } });
  el.value = expert ? m.ok[id] || "" : plain || "";
  return h("div", {}, field(label, expert ? "A pattern (regular expression)" : example, el), h("label", { class: "small muted pz-check" }, h("input", { type: "checkbox", "data-k": `way${i}:pat:${id}`, checked: expert, disabled: expert && plain === null,
    onchange: (e) => { PLAIN.set(key, e.target.checked); draw(); } }), " a pattern, for experts"));
}

function fixes(m, i, args, put) {
  const set = (n, part) => { m.fixes = m.fixes.map((f, k) => (k === n ? { ...f, ...part } : f)); };
  return [m.fixes.map((f, n) => {
    const plain = L.toPlain(f.when), [name, value] = f.pairs[0] || ["", ""], arg = args.find((a) => a.name === name), key = `way${i}:fix${n}`;
    return h("div", { class: "pz-fix small" }, h("span", {}, "When it says"),
      h("input", { "data-k": key + ":when", value: plain === null ? f.when : plain.split("\n").join(" | "), placeholder: "timed out", "aria-label": "Words of the error", oninput: (e) => { set(n, { when: plain === null ? e.target.value : L.toPattern(e.target.value.split("|").join("\n")) }); put(m, true); } }),
      h("span", {}, "set"), h("select", { "data-k": key + ":arg", "aria-label": "What to change", onchange: (e) => { set(n, { pairs: e.target.value ? [[e.target.value, L.toArg(args.find((a) => a.name === e.target.value).type, L.fromArg(value))], ...f.pairs.slice(1)] : [] }); put(m); } },
        h("option", { value: "" }, "pick…"), args.map((a) => h("option", { value: a.name, selected: a.name === name }, LABEL[a.name] || L.labelOf(a.name)))),
      h("span", {}, "to"), h("input", { "data-k": key + ":value", value: L.fromArg(value), placeholder: "900", "aria-label": "The new value", disabled: !name, oninput: (e) => { set(n, { pairs: [[name, L.toArg(arg?.type, e.target.value)], ...f.pairs.slice(1)] }); put(m, true); } }),
      f.pairs.length > 1 ? h("span", { class: "muted" }, "and " + f.pairs.slice(1).map(([k, v]) => `${k} to ${L.fromArg(v)}`).join(", ")) : "",
      h("button", { type: "button", class: "pz-ico", title: "Take this fix out", "aria-label": "Take this fix out", onclick: () => { m.fixes = m.fixes.filter((_, k) => k !== n); put(m); } }, "✕"));
  }), h("div", {}, h("button", { type: "button", class: "btn small", "data-k": `way${i}:fix:add`, onclick: () => { const last = m.fixes.at(-1); if (last && !last.when && !last.pairs.length) return; m.fixes = [...m.fixes, { when: "", pairs: [], say: "" }]; put(m); } }, "＋ Add a fix"))].flat();
}
