// Page Security, "Trusted connections" (core/reach, web/api_phone.py): a list, each with settings of its own (core/reach/own.py). The boxes of a way come from the server, so a new way needs nothing here.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { info, row, toggle, pills } from "./opts.js";

let d = null, typed = {}, timer = 0, said = {}, open = "";      // open: the connection whose name was clicked
const folds = { may: true, how: false };
export const forgetPhone = () => { d = null; said = {}; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const clock = (at) => new Date(at * 1000).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });

export function phoneTab(redraw, tell) {
  if (!d) { api("/api/phone").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading…")]; }
  watch(redraw);
  const send = async (body, done = "", quiet = false) => {      // quiet: he left a box, perhaps by pressing the next button; the page must not be drawn anew under his finger
    try { d = await api("/api/phone", body); said = done ? { [body.way]: done } : {}; } catch (e) { said = { [body.way || ""]: e.message, bad: true }; }
    if (quiet) setTimeout(redraw, 600); else redraw();
    return !said.bad;
  };
  const on = d.ways.filter((w) => w.on);
  return [d.workshop ? h("p", { class: "note" }, "This is the workshop. It never connects, because two copies would take each other's messages. Set it up in your own copy.") : "",
    h("div", { class: "perm-card" }, d.ways.length ? d.ways.map((w) => line(w, send, redraw, on)) : h("div", { class: "muted small pad-y" }, "None yet: nobody can reach your agent from outside."),
      h("div", { class: "row pad-y" }, d.kinds.map((k) => button(`Add ${k.title}`, async () => { if (await send({ add: k.id })) { open = d.added; redraw(); } })), d.waiting ? h("span", { class: "muted small" }, `Waiting to be sent: ${d.waiting}`) : ""),
      said[""] ? h("p", { class: "warn", role: "status" }, said[""]) : ""),
    h("details", { class: "perm-card" }, h("summary", {}, "Not listened to"), row("Strangers", "Everybody who is not you gets no answer, on or off. On: who it was and how often is noted, not what they wrote. It also helps when your own messages are not heard: the reason stands here.", toggle(d.note, (v) => send({ note: v }), "Note who else writes")),
      d.strangers.map((s) => row(s.who, "", h("span", { class: "muted small" }, `${s.why} \u00b7 ${s.n}\u00d7 \u00b7 ${clock(s.at)}`))), d.strangers.length ? h("div", { class: "row pad-y" }, button("Clear", () => send({ strangers: "forget" }))) : ""),
  ].filter(Boolean);
}

/** One connection: its name opens it, its switch stands beside it. */
function line(w, send, redraw, on) {
  const flip = async (v) => { if (v && !await keepTyped(w, send)) return; if (!await send({ way: w.id, on: v })) { open = w.id; redraw(); } };
  return h("div", { "data-phone": w.id }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(open === w.id), onclick: () => { open = open === w.id ? "" : w.id; redraw(); } }, open === w.id ? "\u25be " : "\u25b8 ", h("b", {}, w.title)),
    h("div", { class: w.bad ? "warn small" : "muted small" }, w.on ? links([w.state, w.paired ? "" : "not paired yet"].filter(Boolean).join(", ")) : "Off")), toggle(w.on, flip, `${w.title} on`)),
  open === w.id ? h("div", { class: "pad-y" }, one(w, send), rules(w, send, on)) : said[w.id] && said.bad ? h("p", { class: "warn", role: "status" }, said[w.id]) : "");
}

/** How far the setup is, looked at by the app; the first thing that is missing stands open. */
function setup(w, send) {
  const next = w.setup.find((s) => !s.ok);
  return h("div", { class: "perm-card" }, h("b", {}, next ? "One thing after the other" : "All is there. It starts in a moment."), w.setup.map((s) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("span", { class: s.ok ? "" : s === next ? "warn" : "muted" }, `${s.ok ? "\u2713" : "\u25cb"} ${s.text}`), s === next ? h("div", { class: "small" }, s.more) : ""),
    s === next && s.link ? h("a", { class: "btn small primary", href: s.link, target: "_blank", rel: "noopener" }, "Open the page") : "")),
    h("div", { class: "row pad-y" }, button("Look again now", () => send({ way: w.id, again: true }))));
}

/** Addresses in a text can be clicked: Tailscale asks for his OK on a page of its own. */
const links = (text) => text.split(/(https:\/\/[^\s,]*[\w\/=-]|login\.tailscale\.com\/admin\/dns|tailscale\.com\/download)/).map((t, n) => n % 2 ? h("a", { href: t.startsWith("https") ? t : `https://${t}`, target: "_blank", rel: "noopener" }, t) : t);
const key = (w, f) => `${w.id}.${f.id}`;
/** What he typed and has not kept yet. */
async function keepTyped(w, send, quiet = false) {
  const left = w.fields.filter((f) => typed[key(w, f)] !== undefined), text = left.map((f) => typed[key(w, f)]);
  if (!left.length) return true;
  const ok = await send({ way: w.id, set: Object.fromEntries(left.map((f, n) => [f.id, text[n]])) }, "", quiet);
  if (ok) left.forEach((f, n) => { if (typed[key(w, f)] === text[n]) delete typed[key(w, f)]; });
  return ok;
}

function one(w, send) {
  const box = (f) => row(f.label, f.help, h("span", { class: "answer-wrap" },
    f.kind === "flow" ? h("select", { "aria-label": `${w.title}: ${f.label}`, disabled: d.workshop, onchange: (e) => send({ way: w.id, set: { [f.id]: e.target.value } }) }, h("option", { value: "" }, d.flows.length ? "Choose\u2026" : "None yet: Jobs, Job flows"), d.flows.map((n) => h("option", { value: n, selected: n === f.value }, n))) : h("input", { type: f.secret ? "password" : "text", autocomplete: "off", spellcheck: "false", "aria-label": `${w.title}: ${f.label}`, placeholder: f.secret && f.set ? "Kept, locked by Windows" : f.hint, value: typed[key(w, f)] ?? f.value ?? "", style: "width:230px", disabled: d.workshop,
      oninput: (e) => { typed[key(w, f)] = e.target.value; }, onchange: () => keepTyped(w, send, true) }),
    f.secret && f.set ? button("Remove", async () => await ask(`Remove this: ${f.label}?`) && send({ way: w.id, set: { [f.id]: "" } })) : ""));
  const several = Array.isArray(w.phones);      // the phone page knows several phones, each with its own key
  const code = w.code && (several || !w.paired) ? h("div", { class: "pad-y" }, w.qr ? h("img", { class: "qr", alt: "The picture for the camera of your phone", src: `data:image/svg+xml,${encodeURIComponent(w.qr)}` }) : "", w.pairing, " ", w.url ? h("div", {}, h("code", {}, w.url)) : "", h("code", { class: "secret", style: "font-size:1.5em; letter-spacing:.12em" }, w.code),
    h("div", { class: "muted small" }, `It counts once, until ${new Date(w.ends * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}. This page shows when it has arrived.`)) : "";
  return h("div", {}, h("div", { class: "muted small" }, w.about), w.setup?.length ? setup(w, send) : "", h("details", { open: !w.on && !w.paired }, h("summary", {}, "How to set it up"), h("ol", {}, w.steps.map((s) => h("li", {}, links(s))))),
    row("Name", "What this connection is called on this page.", h("input", { value: w.title, "aria-label": "Name of the connection", onchange: (e) => send({ way: w.id, name: e.target.value }) })), ...w.fields.map(box),
    row("Paired with", "", h("span", { class: "answer-wrap" }, h("span", { class: "muted" }, w.paired ? `Listens only to ${w.paired}` : "Not paired yet: nobody is listened to"),
      w.paired ? button(several ? "Forget all" : "Forget it", async () => await ask("It then listens to nobody until you pair a phone again. Forget it?") && send({ way: w.id, unpair: true })) : button(w.code ? "New code" : "Make the code", () => send({ way: w.id, pair: true })), several && w.paired ? button(w.code ? "New code" : "Add a phone", () => send({ way: w.id, pair: true })) : "")), code,
    ...(several ? w.phones.map((p) => row(p.name, `Paired ${clock(p.since)}, last seen ${clock(p.seen)}`, button("Remove", async () => await ask(`Remove ${p.name}? It can not reach Symphony any more until you pair it again.`) && send({ way: w.id, drop: p.id })))) : []),
    row("Test", "", button("Send me a test", () => send({ way: w.id, test: true }, "Sent. Look there."))),
    said[w.id] ? h("p", { class: said.bad ? "warn" : "note", role: "status" }, said[w.id]) : "", h("div", { class: "muted small pad-y" }, w.open));
}

/** What may be allowed from there and how it behaves: only for this connection. */
function rules(w, send, on) {
  const put = (id, value) => send({ way: w.id, option: { [id]: value } });
  const field = (s) => s.type === "switch" ? toggle(s.value, (v) => put(s.id, v), s.label) : s.type === "choice" ? pills(s.choices, s.value, (v) => put(s.id, v), s.label)
    : h("span", { class: "answer-wrap" }, h("input", { type: s.type === "number" ? "number" : "text", min: s.min, max: s.max, value: s.value, "aria-label": s.label, autocomplete: "off", onchange: (e) => put(s.id, e.target.value) }), s.unit ? h("span", { class: "muted small" }, s.unit) : "");
  const back = (s) => s.value === s.default ? "" : h("button", { type: "button", class: "link undo-dot", title: "Back to the default", "aria-label": "Back to the default", onclick: () => put(s.id, s.default) }, "\u21ba");
  const start = async (x) => { if (x.id === "all" && !await ask(`${x.help} Whoever holds your phone or gets into your mail could do all of it too. Set this for ${w.title}?`)) return; send({ way: w.id, start: x.id }); };
  const [may, how] = ["phone_may", "phone"].map((id) => w.groups.find((g) => g.id === id));
  return h("div", {}, h("details", { open: folds.may, ontoggle: (e) => { folds.may = e.target.open; } }, h("summary", {}, may.title, info("Only for this connection. What needs no yes at the PC needs none here: the page Permissions counts as always. This table is about the questions. \"Only at the PC\": it is not done, and the question waits on the page Waiting for you.")),
    h("div", { class: "row pad-y", style: "flex-wrap:wrap" }, "Start from: ", d.starts.map((x) => h("span", {}, button(x.title, () => start(x), w.start === x.id ? "primary" : ""), info(x.help)))), w.start === "talk" ? h("p", { class: "muted small pad-y" }, "It only answers, reads and looks things up. To allow more, start from another set.") : may.items.map((s) => row(s.label, s.help, h("span", { class: "answer-wrap" }, back(s), field(s))))),
  h("details", { open: folds.how, ontoggle: (e) => { folds.how = e.target.open; } }, h("summary", {}, "Times and behavior"),
    row("Job results", "They go to one connection.", d.first === w.id ? h("span", { class: "muted" }, "Yes") : w.on ? button("Send them here", () => send({ first: w.id })) : h("span", { class: "muted" }, on.length ? `They go to ${on.find((x) => x.id === d.first)?.title || on[0].title}` : "Switch it on first")),
    how.items.filter((s) => s.id !== "phone.quiet_to").map((s) => row(s.label, s.help, h("span", { class: "answer-wrap" }, back(s), field(s), ...(s.id === "phone.quiet_from" ? ["to", field(how.items.find((x) => x.id === "phone.quiet_to"))] : []))))),
  h("div", { class: "row pad-y" }, button("Remove this connection", async () => { if (await ask(`Remove ${w.title}, with its key and its settings?`) && await send({ way: w.id, remove: true })) open = ""; })));
}

/** While it connects or waits for the code, the page looks again by itself; not while he types. */
function watch(redraw) {
  clearTimeout(timer);
  if (!d.ways.some((w) => w.on && (!w.connected || w.code))) return;
  timer = setTimeout(async () => {
    const page = document.querySelector("#view-tools");
    if (!page.querySelector("[data-phone]")) return;      // he is on another page
    if (page.classList.contains("hidden") || document.hidden || page.contains(document.activeElement) && document.activeElement.tagName === "INPUT" && document.activeElement.type !== "checkbox") return watch(redraw);
    const got = await api("/api/phone").catch(() => null);
    if (got && d && JSON.stringify(got) !== JSON.stringify(d)) { d = got; redraw(); } else if (d) watch(redraw);
  }, 2500);
}
