// Page General, part "Updates" (web/api_updates.py). What is new, was updated or went wrong stands here and nowhere else (his word 12-27).
import { api, h } from "./api.js";
import { restart } from "./restart.js";

let box = null, st = null, tell = "", timer = null, wanted = "", all = false;      // wanted: the version he pressed Install for; when it is here the app restarts by itself

const button = (text, onclick, more = "") => h("button", { type: "button", class: `btn small ${more}`, onclick }, text);

// ---------- the part on the App page ----------
export function showUpdates(where) { box = where; tell = drawn = ""; refresh(); }
export function hideUpdates() { clearTimeout(timer); box = null; }

async function refresh() {
  clearTimeout(timer);
  if (!box) return;
  try { st = await api("/api/updates"); } catch (e) { tell = e.message; }
  if (all && st && !st.text) { all = false; if (st.own.ready || st.parts.some((p) => p.ready)) { tell = ""; draw(); await restart("Putting in the updates"); } else tell = st.own.said || "Nothing could be fetched."; }
  if (wanted && st?.own.ready === wanted) { const v = wanted; wanted = ""; tell = ""; draw(); await restart(`Putting in version ${v}`); } else if (wanted && !st?.text) { wanted = ""; tell = st?.own.said || "It could not be fetched."; }
  draw();
  if (box) timer = setTimeout(refresh, st?.text ? 700 : 10000);
}

const send = (body, wait = "") => async () => {
  tell = wait;
  if (wait) draw();
  try { st = await api("/api/updates", body); tell = st.said || ""; } catch (e) { tell = e.message; }
  refresh();
};

function stands(p) {
  if (p.ready) return `${p.ready} is here. It is used from the next start of the app on (the round arrow at the bottom left)`;
  if (p.error) return p.error;
  if (!p.newest) return "Not looked up yet";
  if (!p.newer) return "This is the newest";
  return p.bad ? `${p.newest} is out, but is not used: ${p.bad}` : `${p.newest} of ${p.date} is out (${p.mb} MB)`;
}

let open = false, drawn = "";                          // "What is new" stays as he left it; nothing is drawn anew when nothing changed (it folded itself every 10 seconds, 12-27)
const alone = (on, body, name) => h("input", { type: "checkbox", class: "switch", role: "switch", checked: on, "aria-label": `Update ${name} by itself`, onchange: (e) => send(body(e.target.checked))() });
const line = (title, now, state, buttons, by) => h("div", { class: "update-row" }, h("div", { class: "perm-text" }, h("b", {}, title), ` ${now}`, h("div", { class: "muted small" }, state)), h("div", { class: "row update-buttons" }, buttons), h("div", { class: "update-by" }, by));

function draw() {
  if (!box || !st) return;
  const key = JSON.stringify([st, tell, wanted]);
  if (key === drawn && box.childElementCount) return;
  drawn = key;
  const own = st.own, list = (items) => h("ul", { class: "small" }, items.map((n) => h("li", {}, n)));
  const look = async () => { tell = "Looking\u2026"; draw(); try { if (!own.workshop) st = await api("/api/updates", { own: "look" }); st = await api("/api/updates", { check: true }); tell = st.said || ""; } catch (e) { tell = e.message; } refresh(); };
  const open_ = st.parts.filter((p) => p.open).length + (own.found && !own.ready ? 1 : 0);
  const when = st.looked ? `Last looked ${new Date(st.looked * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "Not looked yet";
  const mine = own.workshop ? [line("Symphony workshop", own.now, "In the making. This copy gets its changes from the builders, not from here.", "", "")]
    : [line("Symphony", own.now, own.ready ? `${own.ready} is here and waits for a restart` : own.found ? `${own.found.version} is out` + (own.bad ? `, but it did not start: ${own.bad}` : "") : "This is the newest",
      [own.back && !own.ready ? button(`Go back to ${own.back}`, send({ own: "back" })) : "", own.ready ? button("Restart and use it", () => restart(`Putting in version ${own.ready}`), "primary") : own.found && !wanted ? button("Install", () => { wanted = own.found.version; send({ own: "get" })(); }, "primary") : ""],
      alone(own.alone, (on) => ({ own: { alone: on } }), "Symphony")),
    own.found && !own.ready ? list(own.found.news) : h("details", { class: "update-news", open, ontoggle: (e) => { open = e.target.open; } }, h("summary", { class: "small" }, `What is new in ${own.now}`), list(own.news)),
    wanted ? h("div", { class: "small", role: "status" }, `Downloading ${wanted}: ${own.loaded} MB. Then Symphony restarts by itself, which takes about half a minute.`, h("div", { class: "bar moving" }, h("div", {}))) : own.said ? h("div", { class: "muted small" }, own.said) : ""];
  box.replaceChildren(h("div", { class: "perm-card" },
    h("div", { class: "row update-top" }, button("Look for new versions", look), h("span", { class: "muted small grow" }, st.text || tell || when), open_ > 1 && !st.text && !wanted && !all ? button(`Install all ${open_}`, () => { all = true; send({ all: true })(); }, "primary") : "", h("span", { class: "muted small" }, "By itself")),
    ...mine, ...st.parts.map((p) => line(p.name, p.now, stands(p), [p.back ? button(`Go back to ${p.back}`, send({ back: p.id })) : "", p.open && !st.text ? button("Install", send({ get: p.id }), "primary") : ""], alone(p.alone, (on) => ({ alone: { id: p.id, on } }), p.name))),
    ...st.news.filter((n) => !/^Symphony \S+ is out/.test(n.text)).map((n) => h("div", { class: "row small" }, h("span", { class: "grow" }, n.text), n.back ? button("Go back", send({ back: n.part })) : "", button("OK", send({ seen: n.id }))))));
}
