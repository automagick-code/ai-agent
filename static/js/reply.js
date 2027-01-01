// One message on the chat page. A reply is a row of parts in the order they happened: thinking, text, tool steps, compressions.
// While it grows, only the part that changes is touched. So what you opened stays open, what you selected stays selected,
// and nothing jumps.
import { h } from "./api.js";
import { called } from "./act_line.js";
import { copyButton } from "./copybtn.js";
import * as aloud from "./aloud.js";
import * as choices from "./choices.js";
import * as pictures from "./pictures.js";
import { offerRow } from "./pytest_offer.js";
import { wayRow } from "./way_offer.js";
import { file, linked } from "./file_links.js";
import { atFirst, live } from "./live_open.js";
import { render } from "./md.js";

export const clock = (t) => h("span", { class: "when" }, t ? new Date(t).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" }) : "");

// ---------- the data ----------
const last = (m) => m.parts[m.parts.length - 1];

// Adds one event to the message. Returns the part it belongs to, or null when it is not a part.
export function take(m, ev) {
  m.parts ||= [];
  const grow = (kind) => {
    let p = last(m);
    if (!p || p.kind !== kind) m.parts.push(p = { kind, text: "", time: Date.now() });
    p.text += ev.text;
    return p;
  };
  if (ev.type === "reasoning") { if (!ev.text) return null; return grow("think"); }
  if (ev.type === "content") {
    m.content += ev.text;
    const p = last(m);
    if (!ev.text.trim() && p?.kind !== "text") return null;          // only a blank line between two steps
    return grow("text");
  }
  if (ev.type === "tool" || ev.type === "checked") {
    const p = { kind: "tool", name: ev.name, detail: ev.detail, ok: ev.ok, result: ev.result, time: Date.now(), ...(ev.look ? { look: ev.look, why: ev.why } : {}), ...(ev.say ? { say: ev.say } : {}), ...(ev.offer ? { offer: ev.offer } : {}) };
    m.parts.push(p);
    return p;
  }
  if (ev.type === "got") { const p = { kind: "got", files: ev.files, time: Date.now() }; m.parts.push(p); return p; }      // a download: what, from where, why
  if (ev.type === "cut") {
    let p = [...m.parts].reverse().find((x) => x.kind === "cut" && !x.done);
    if (!p) m.parts.push(p = { kind: "cut", time: Date.now() });
    if (ev.state === "done") Object.assign(p, { done: true, before: ev.before, after: ev.after, seconds: ev.seconds, notes: ev.notes, saved: ev.saved });
    return p;
  }
  return null;
}

// ---------- the page ----------
const k = (n) => n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n ?? "?");

function cutText(p) {
  if (!p.done) return "Compressing the context…";
  return `Context compressed here: ${k(p.before)} → ${k(p.after)} tokens` + (p.seconds ? `, ${p.seconds}s` : "") + (p.notes ? ". Its notes to itself" : "");
}

// Makes the element of one part. Its update() brings it up to date without making it again.
function view(p, running = false) {
  if (p.kind === "text") {
    const text = document.createTextNode(p.text.trimStart());
    const el = h("div", { class: "text" }, text);
    return { el, update: () => add(text, p.text.trimStart()), close: () => { if (!el.classList.contains("md")) { el.classList.add("md"); el.replaceChildren(...render(p.text.trim(), { chat: true })); } } };
  }
  if (p.kind === "think") {
    const text = document.createTextNode(p.text);
    const el = h("details", { class: "think", open: !running && atFirst("think") }, h("summary", {}, "Thinking", clock(p.time)), h("div", { class: "think-text" }, text)), now = running ? live(el, "think") : null;
    return { el, update: () => { add(text, p.text); now?.grown(); }, close: () => now?.shut() };
  }
  if (p.kind === "got") return { el: gotCard(p), update: () => {} };
  if (p.kind === "cut") {
    const line = h("summary", {}, cutText(p), clock(p.time)), notes = h("div", { class: "think-text" });
    const el = h("details", { class: "cut-note" + (p.done ? "" : " busy") }, line, notes);
    const update = () => {
      line.firstChild.data = cutText(p);
      el.classList.toggle("busy", !p.done);
      notes.textContent = (p.notes || (p.done ? "Older results and messages were left out or shortened." : "")) + (p.saved?.length ? "\n\nSaved to memory:\n" + p.saved.map((x) => "- " + x).join("\n") : "");
    };
    update();
    return { el, update };
  }
  const el = h("details", { class: "tool-use" + (p.ok ? "" : " failed") + (p.look ? " look" : "") },
    h("summary", {}, `${p.ok ? "🔧" : "⚠"} `, ...linked(p.say ? p.say.replace(/^./, (c) => c.toUpperCase()) : `${called(p.name)}${p.detail ? `: ${p.detail}` : ""}`), p.ok ? "" : " (did not work)", page(p), clock(p.time), p.look ? h("button", { type: "button", class: "look-mark", title: "What it did, put back, or: this is fine", onclick: (e) => { e.preventDefault(); dispatchEvent(new CustomEvent("agent-open", { detail: p.look })); } }, p.why) : ""), ...answer(p));
  const now = running ? live(el, "tool") : null;
  return { el: p.offer ? h("div", {}, el, offerRow(p.offer)) : el, update: () => {}, close: () => now?.shut() };
}

/** What it downloaded, as a card that stays in the chat (his word 01-01 15:39). */
function gotCard(p) {
  return h("div", { class: "got-card" }, h("b", {}, "Downloaded"), p.files.slice(0, 6).map((f) => h("div", { class: "small" }, file(f.path, f.name), h("span", { class: "muted" }, ` ${f.size}${f.site || f.url ? `, from ${f.site || f.url}` : ""}`),
    f.why ? h("div", {}, `Why: ${f.why}`) : "", f.signed || f.defender ? h("div", { class: "muted" }, [f.signed, f.defender].filter(Boolean).join(". ")) : "", f.safe ? "" : h("div", { class: "muted" }, "It can not run this without your yes."))),
    p.files.length > 6 ? h("div", { class: "muted small" }, `and ${p.files.length - 6} more: Computer use, Browser, "Downloads"`) : "");
}

/** The web page a step was on, when its line does not say it already: a click opens it. */
function page(p) {
  if (!["web_fetch", "browser"].includes(p.name)) return "";
  const url = (/Page ['"][^\n]*['"] at (https?:\S+)/.exec(p.result || "") || /^(https?:\S+)/.exec(p.detail || "") || [])[1];
  return !url || (!p.say && (p.detail || "").includes(url)) ? "" : h("a", { class: "step-page", href: url, target: "_blank", rel: "noreferrer", title: url }, "open the page");
}

/** What a step gave back. Of a web page only what counts for him; the text the model read is one more click away (his word 12-28 21:49: "completely unreadable"). */
function answer(p) {
  const text = String(p.result || ""), at = text.search(/<<<[0-9a-f]{6}/);
  if (p.name !== "browser" || at < 0) return [h("div", { class: "think-text" }, ...linked(text))];
  const page = /Page '([^\n]*)' at (https?:\S+)/.exec(text) || /Page "([^\n]*)" at (https?:\S+)/.exec(text), first = text.slice(0, page ? page.index : at).trim();
  return [h("div", { class: "think-text" }, first && first !== "Pressed." ? h("div", {}, ...linked(first)) : "", page ? h("div", {}, h("b", {}, page[1]), h("br"), h("a", { href: page[2], target: "_blank", rel: "noreferrer" }, page[2].replace(/^https?:\/\//, "").slice(0, 90))) : ""),
    h("details", { class: "seen-page" }, h("summary", {}, "What the model got to read"), h("div", { class: "think-text" }, ...linked(text.slice(at + 9).trim())))];
}

// Only the new end is added: a selection in the earlier text stays.
function add(node, text) {
  if (text.startsWith(node.data)) { if (text.length > node.data.length) node.appendData(text.slice(node.data.length)); } else node.data = text;
}

// Replies saved by older versions have no parts: thinking, steps, then the text.
function older(m) {
  if (m.parts) return m.parts;
  return [...(m.tools || []).map((t) => ({ kind: "tool", ...t })), ...(m.reasoning ? [{ kind: "think", text: m.reasoning, time: m.thought }] : []),
    ...(m.content ? [{ kind: "text", text: m.content }] : [])];
}

// The element of a whole message, with update() for while it grows. extra = { ask, changed }: cards that belong under it.
export function message(m, extra) {
  const body = h("div", { class: "parts" }), under = h("div", {}), speed = h("span", { class: "muted" });
  const el = h("div", { class: "msg " + m.role }, h("div", { class: "role" }, m.role === "user" ? "You" : "Model", speed, clock(m.time)), body, under);
  if (m.pics?.length) el.insertBefore(pictures.row(m.pics), body);
  const shown = new Map();
  let state = "", newest = null;
  const update = () => {
    for (const p of older(m)) {
      if (!shown.has(p)) {
        newest?.close?.();                          // no empty lines between a text and the step after it
        const made = newest = view(p, Boolean(m.parts) && !m.done && m.role !== "user");
        shown.set(p, made);
        body.append(made.el);
      } else if (p === last({ parts: older(m) }) || p.kind === "cut") shown.get(p).update();
    }
    if (m.done && m.role !== "user") newest?.close?.();      // finished: now with bold, lists and code
    speed.textContent = m.tps ? ` · ${m.tps.toFixed(1)} tok/s` : "";
    const now = JSON.stringify([m.ask?.id, m.way?.site, m.error, m.changed?.id, m.undone, m.undoNote, m.done, !shown.size, m.role === "user" && m.content]);
    if (now === state) return;                       // what stands under it did not change
    state = now;
    const rows = [];
    if (m.ask) rows.push(extra.ask(m));
    if (m.error) rows.push(h("div", { class: "error" }, m.error));
    if (!shown.size && !rows.length && !m.pics?.length) rows.push(h("div", { class: "muted" }, "…"));
    if (m.content && (m.done || m.role === "user")) rows.push(h("span", { class: "row" }, copyButton(m.content.trim()), m.role === "user" ? "" : aloud.button(m.content)));
    if (m.unsure?.length) rows.push(h("div", { class: "small muted" }, `The model was told that these words are not sure: ${m.unsure.join(", ")}`));
    if (m.asis) rows.push(h("details", { class: "small muted" }, h("summary", {}, "As I said it"), h("div", { class: "text" }, m.asis)));      // he dictated it, and it was cleaned up
    if (m.changed) rows.push(extra.changed(m));
    if (m.way) rows.push(wayRow(m.way));
    if (m.done && m.role !== "user" && m.content && extra.say) rows.push(choices.row(m.content, extra.say));
    if (m.done) rows.push(h("div", { class: "done" }, (m.ended || "finished") + " ", clock(m.done)));
    under.replaceChildren(...rows);
  };
  update();
  return { el, update };
}
