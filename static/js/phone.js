// Page Jobs, "Phone" (core/reach, web/api_phone.py): the ways to talk to the agent from outside. The boxes of a way come from the server, so a new way needs nothing here.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, row, toggle, pills } from "./opts.js";

let d = null, typed = {}, timer = 0, said = {};
export const forgetPhone = () => { d = null; said = {}; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const clock = (at) => new Date(at * 1000).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });

export function phoneTab(redraw, tell, groups) {
  if (!d) { api("/api/phone").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading…")]; }
  watch(redraw);
  const send = async (body, done = "", quiet = false) => {      // quiet: he left a box, perhaps by pressing the next button; the page must not be drawn anew under his finger
    try { d = await api("/api/phone", body); said = done ? { [body.way]: done } : {}; } catch (e) { said = { [body.way || ""]: e.message, bad: true }; }
    if (quiet) setTimeout(redraw, 600); else redraw();
    return !said.bad;
  };
  const on = d.ways.filter((w) => w.on);
  return [d.workshop ? h("p", { class: "note" }, "This is the workshop. It never connects, because two copies would take each other's messages. Set it up in your own copy.") : "",
    ...d.ways.flatMap((w) => one(w, send, redraw)),
    on.length > 1 || d.waiting ? h("div", { class: "perm-card" },
      on.length > 1 ? row("Results of timed jobs go to", "", pills(on.map((w) => [w.id, w.title]), d.first && on.some((w) => w.id === d.first) ? d.first : on[0].id, (id) => send({ first: id }))) : "",
      d.waiting ? row("Waiting to be sent", "", h("span", { class: "muted" }, String(d.waiting))) : "") : "",
    ...groups(["phone_may"], [], true, { phone_may: "What needs no yes at the PC needs none here: the page Permissions counts as always. This table is only about the questions. \"Only at the PC\": it is not done, and the question waits on the page Waiting for you." }),
    h("div", { class: "perm-card" }, d.never.map((n) => row(n.label, n.help, h("span", { class: "muted" }, "Never from outside")))),
    ...groups(["phone"]),
    head("Not listened to", d.strangers.length ? button("Clear", () => send({ strangers: "forget" })) : "", "Everybody who is not you gets no answer. Only who it was and how often is noted, not what they wrote."),
    h("div", { class: "perm-card" }, d.strangers.length ? d.strangers.map((s) => row(s.who, "", h("span", { class: "muted small" }, `${s.why} · ${s.n}× · ${clock(s.at)}`))) : h("div", { class: "muted small pad-y" }, "Nobody until now.")),
  ].filter(Boolean);
}

function one(w, send, redraw) {
  const key = (f) => `${w.id}.${f.id}`;
  const keep = async (quiet = false) => {
    const open = w.fields.filter((f) => typed[key(f)] !== undefined), text = open.map((f) => typed[key(f)]);
    if (!open.length) return true;
    const ok = await send({ way: w.id, set: Object.fromEntries(open.map((f, n) => [f.id, text[n]])) }, "", quiet);
    if (ok) open.forEach((f, n) => { if (typed[key(f)] === text[n]) delete typed[key(f)]; });
    return ok;
  };
  const box = (f) => row(f.label, f.help, h("span", { class: "answer-wrap" },
    h("input", { type: f.secret ? "password" : "text", autocomplete: "off", spellcheck: "false", "aria-label": `${w.title}: ${f.label}`, placeholder: f.secret && f.set ? "Kept, locked by Windows" : f.hint, value: typed[key(f)] ?? f.value ?? "", style: "width:230px", disabled: d.workshop,
      oninput: (e) => { typed[key(f)] = e.target.value; }, onchange: () => keep(true) }),
    f.secret && f.set ? button("Remove", async () => await ask(`Remove this: ${f.label}?`) && send({ way: w.id, set: { [f.id]: "" } })) : ""));
  const state = said[w.id] ? h("p", { class: said.bad ? "warn" : "note", role: "status" }, said[w.id]) : "";
  const code = w.code && !w.paired ? h("div", { class: "pad-y" }, w.pairing, " ", h("code", { class: "secret", style: "font-size:1.5em; letter-spacing:.12em" }, w.code),
    h("div", { class: "muted small" }, `It counts once, until ${new Date(w.ends * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}. This page shows when it has arrived.`)) : "";
  return [head(w.title, "", w.about),
    h("div", { class: "perm-card", "data-phone": w.id },
      h("details", { open: !w.on && !w.paired }, h("summary", {}, "How to set it up"), h("ol", {}, w.steps.map((s) => h("li", {}, s)))),
      ...w.fields.map(box),
      row(`${w.title} on`, w.on ? w.state : "", toggle(w.on, async (on) => { if (on && !await keep()) return; send({ way: w.id, on }); }, `${w.title} on`)),
      row("Your phone", "", h("span", { class: "answer-wrap" }, h("span", { class: "muted" }, w.paired ? `Listens only to ${w.paired}` : "Not paired yet: nobody is listened to"),
        w.paired ? button("Forget it", async () => await ask("It then listens to nobody until you pair a phone again. Forget it?") && send({ way: w.id, unpair: true })) : button(w.code ? "New code" : "Make the code", () => send({ way: w.id, pair: true })))),
      code,
      row("Test", "", button("Send me a test", () => send({ way: w.id, test: true }, "Sent. Look at your phone."))),
      state,
      h("div", { class: "muted small pad-y" }, w.open))];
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
