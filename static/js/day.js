// Page Jobs, "What it did": one day at a time (core/day.py), a summary by the model on a click, and every evening by itself when he wants that.
import { api, h } from "./api.js";
import { info, row, toggle } from "./opts.js";
import { render } from "./md.js";
import { openChat } from "./chat.js";

let d = null, at = "", asked = "", busy = false, open = new Set();
const stamp = (t) => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
const date = (text) => new Date(`${text}T12:00:00`), step = (text, n) => { const t = date(text); t.setDate(t.getDate() + n); return stamp(t); };
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const name = (path) => path.split(/[\\/]/).pop();

export const forgetDay = () => { d = null; at = asked = ""; };

export function dayTab(redraw, tell) {
  const today = stamp(new Date());
  at ||= today;
  const get = (day) => { at = asked = day; api(`/api/day?day=${day}`).then((x) => { if (x.day === at) { d = x; redraw(); } }).catch((e) => tell(e.message, true)); };
  if (asked !== at) get(at);
  if (!d) return [h("p", { class: "muted small" }, "Loading\u2026")];
  const title = d.day === today ? "Today" : d.day === step(today, -1) ? "Yesterday" : date(d.day).toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
  const arrow = (label, text, n, off) => h("button", { type: "button", class: "btn small", "aria-label": label, title: label, disabled: off, onclick: () => get(step(d.day, n)) }, text);
  const sum = async () => {
    busy = true; redraw();
    try { const x = await api("/api/day", { sum: d.day }); if (x.day === at) d = x; tell(""); } catch (e) { tell(e.message === "stopped" ? "Stopped." : e.message, e.message !== "stopped"); }
    busy = false; redraw();
  };
  const evening = async (on, time) => { try { d.evening = (await api("/api/day", { evening: { on, time } })).evening; tell(""); } catch (e) { tell(e.message, true); } redraw(); };
  const link = (r) => (r.open ? h("button", { type: "button", class: "link", onclick: () => openChat({ chat: r.open, old: r.old }).catch((e) => tell(e.message, true)) }, "Open the chat") : "");
  const part = (label, rows, one, help = "", empty = "") => (rows.length || empty ? [h("h1", {}, `${label}${rows.length ? ` (${rows.length})` : ""}`, help ? info(help) : ""), h("div", { class: "perm-card" }, rows.length ? rows.map(one) : h("div", { class: "muted small pad-y" }, empty))] : []);
  const line = (label, texts, right = "") => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, label), texts.filter(Boolean).map((t) => (typeof t === "string" ? h("div", { class: "muted small" }, t) : t))), right);
  const fold = (id, label, inner) => h("details", { class: "small", open: open.has(id), ontoggle: (e) => { if (e.target.open) open.add(id); else open.delete(id); } }, h("summary", {}, label), inner);
  const files = (r) => ["made", "changed", "deleted"].filter((k) => r.count[k]).map((k) => fold(`${r.chat}${k}`, `${r.count[k]} ${k}: ${r[k].slice(0, 3).map(name).join(", ")}${r.count[k] > 3 ? "\u2026" : ""}`, h("pre", {}, r[k].join("\n") + (r.count[k] > r[k].length ? `\nand ${r.count[k] - r[k].length} more` : ""))));
  const nothing = !["timed", "chats", "files", "waiting", "learned", "failed"].some((k) => d[k].length), text = h("div", { class: "day-sum" });
  if (d.sum.text) text.replaceChildren(...render(d.sum.text, { chat: true }));
  const KIND = { timer: "Timed job", check: "Check", reminder: "Reminder", news: "Message" };
  return [h("div", { class: "row day-head" }, arrow("The day before", "\u2190", -1, false), h("h1", {}, title), arrow("The day after", "\u2192", 1, d.day >= today), h("input", { type: "date", value: d.day, max: today, "aria-label": "Day", onchange: (e) => e.target.value && get(e.target.value) })),
    h("div", { class: "perm-card pad" }, d.sum.text ? text : h("div", { class: "muted small" }, nothing ? "Nothing was done on this day." : "The loaded model can tell this day in a few sentences."),
      nothing ? "" : h("div", { class: "row" }, h("button", { type: "button", class: "btn small primary", disabled: busy, onclick: sum }, busy ? "Reading\u2026" : d.sum.text ? "Sum it up again" : "Sum it up"), busy ? h("button", { type: "button", class: "btn small", onclick: () => api("/api/day", { stop: true }).catch(() => {}) }, "Stop") : "", d.sum.text ? h("span", { class: "muted small" }, `Written ${new Date(d.sum.at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`) : "")),
    ...part("Waiting for you", d.waiting, (r) => line(r.what, [r.why, r.title && `In: ${r.title}`], link(r)), "Allow or refuse it under Permissions, Waiting for you."),
    ...part("Went wrong", d.failed, (r) => line(r.what + (r.times > 1 ? `, ${r.times} times` : ""), [r.why, r.title && `In: ${r.title}`], link(r)), "Tools that gave an error are here too, also when the model then found another way."),
    ...part("Timed jobs", d.timed, (r, n) => line(r.what, [`${clock(r.at)} \u00b7 ${KIND[r.kind]}${r.late ? ", late" : ""}${r.bad ? ", did not work" : ""}`, r.said && r.said !== r.what ? fold(`t${r.at}${n}`, r.said.split("\n")[0].slice(0, 140) || "Result", h("pre", {}, r.said)) : ""], link(r)), "What ran and told you something. A check that had nothing to tell is not here.", nothing ? "" : "None ran."),
    ...part("Chats", d.chats, (r) => line(r.title, [`Last at ${clock(r.at)}`, ...r.asks.map((a) => `\u201c${a}\u201d`), r.more ? `and ${r.more} more` : ""], link(r))),
    ...part("Files", d.files, (r) => line(r.title || "A chat that is gone", files(r), link(r)), "What it made, changed or deleted, as far as there is a copy for Undo. What you took back is not counted."),
    ...part("Learned", d.learned, (r) => line(r.what, [r.waits ? "Waits for your Keep under Tools, Lessons" : r.kind === "lesson" ? "Lesson" : "On the card of the tool"])),
    h("h1", {}, "Every evening"), h("div", { class: "perm-card" }, row("Tell me every evening", "The model sums up the day, and it comes into the chat Timers with a Windows message. As with every timed job, the app then stays open in the background when you close its window. It also stands under Timed jobs. No model there: you get the plain list.",
      h("span", { class: "answer-wrap" }, "at", h("input", { type: "time", value: d.evening.time, "aria-label": "At what time", onchange: (e) => { d.evening.time = e.target.value; if (d.evening.on) evening(true, e.target.value); } }), toggle(d.evening.on, (on) => evening(on, d.evening.time), "Tell me every evening"))))];
}
