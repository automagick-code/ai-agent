// Page General, part "Updates" (web/api_updates.py). What is new, was updated or went wrong stands here and nowhere else (his word 12-27).
import { api, h } from "./api.js";
import { restart } from "./restart.js";

let film = null;                                       // ffmpeg, for videos: got here; once the app has it, it is a part like the others (core/updates.py)
let box = null, st = null, tell = "", timer = null, wanted = "", all = false;      // wanted: the version he pressed Install for; when it is here the app restarts by itself

const button = (text, onclick, more = "") => h("button", { type: "button", class: `btn small ${more}`, onclick }, text);

// ---------- the part on the App page ----------
export function showUpdates(where) { box = where; tell = drawn = ""; refresh(); }
export function hideUpdates() { clearTimeout(timer); box = null; }

async function refresh() {
  clearTimeout(timer);
  if (!box) return;
  try { st = await api("/api/updates"); film = (await api("/api/video").catch(() => null))?.ffmpeg || film; } catch (e) { tell = e.message; }
  if (all && st && !st.text) { all = false; if (st.own.ready || st.parts.some((p) => p.ready)) { tell = ""; draw(); await restart("Putting in the updates"); } else tell = st.own.said || (st.parts.some((p) => p.open) ? "Nothing could be fetched." : ""); }
  if (wanted && st?.own.ready === wanted) { const v = wanted; wanted = ""; tell = ""; draw(); await restart(`Putting in version ${v}`); } else if (wanted && !st?.own.getting) { wanted = ""; tell = st?.own.said || "It could not be fetched."; }
  draw();
  if (box) timer = setTimeout(refresh, st?.text || st?.own.getting || film?.running ? (wanted ? 300 : 700) : 10000);
}

const send = (body, wait = "") => async () => {
  tell = wait;
  if (wait) draw();
  try { st = await api("/api/updates", body); tell = st.said || ""; } catch (e) { tell = e.message; }
  refresh();
};

const movie = (what) => async () => { tell = ""; try { film = (await api("/api/video/ffmpeg", { do: what })).ffmpeg; } catch (e) { tell = e.message; } refresh(); };

function stands(p) {
  if (p.ready) return `${p.ready} is here. It is used from the next start of the app on (the round arrow at the bottom left)`;
  if (p.error) return p.error;
  if (!p.newest) return "Not looked up yet";
  if (!p.newer) return p.done && Date.now() / 1000 - p.done < 7 * 86400 ? `This is the newest, updated ${new Date(p.done * 1000).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}` : "This is the newest";
  return p.bad ? `${p.newest} is out, but is not used: ${p.bad}` : `${p.newest} of ${p.date} is out (${p.mb} MB)`;
}

let open = false, before = false, drawn = "";                          // "What is new" stays as he left it; nothing is drawn anew when nothing changed (it folded itself every 10 seconds, 12-27)
const alone = (on, body, name) => h("input", { type: "checkbox", class: "switch", role: "switch", checked: on, "aria-label": `Auto-update ${name}`, onchange: (e) => send(body(e.target.checked))() });
const line = (title, now, state, buttons, by) => h("div", { class: "update-row" }, h("div", { class: "perm-text" }, h("b", {}, title), ` ${now}`, h("div", { class: "muted small" }, state)), h("div", { class: "row update-buttons" }, buttons), h("div", { class: "update-by" }, by));

function draw() {
  if (!box || !st) return;
  const key = JSON.stringify([st, tell, wanted, film]);
  if (key === drawn && box.childElementCount) return;
  drawn = key;
  const own = st.own, share = Math.min(1, own.bytes / (own.size || 1)), list = (items) => h("ul", { class: "small" }, items.map((n) => h("li", {}, n))), older = (rows) => (rows || []).flatMap((p) => [h("div", { class: "muted small" }, p.version), list(p.news)]);
  const num = (v) => String(v || "").split(".").reduce((n, x) => n * 1000 + Number(x), 0), since = own.back && num(own.back) < num(own.now) ? own.back : "";      // the version he had before: all that came after it is new to him
  const fresh = (own.past || []).filter((p) => since && num(p.version) > num(since)), gone = (own.past || []).filter((p) => !fresh.includes(p));
  const look = async () => { tell = "Looking\u2026"; draw(); try { if (!own.workshop) { st = await api("/api/updates", { own: "look" }); draw(); } st = await api("/api/updates", { check: true }); tell = st.said || ""; } catch (e) { tell = e.message; } refresh(); };
  const open_ = st.parts.filter((p) => p.open).length + (own.found && !own.ready ? 1 : 0);
  const when = st.looked ? `Last looked ${new Date(st.looked * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "Not looked yet";
  const mine = own.workshop ? [line("Symphony workshop", own.now, "In the making. This copy gets its changes from the builders, not from here.", "", "")]
    : [line("Symphony", own.now, own.ready ? `${own.ready} is here and waits for a restart` : own.found ? `${own.found.version} is out` + (own.bad ? `, but it did not start: ${own.bad}` : "") : "This is the newest",
      [own.back && !own.ready ? button(`Go back to ${own.back}`, send({ own: "back" })) : "", own.ready ? button("Restart and use it", () => restart(`Putting in version ${own.ready}`), "primary") : own.found && !wanted ? button("Install", () => { wanted = own.found.version; send({ own: "get" })(); }, "primary") : ""],
      alone(own.alone, (on) => ({ own: { alone: on } }), "Symphony")),
    own.found && !own.ready ? h("div", {}, list(own.found.news), older(own.found.past)) : h("details", { class: "update-news", open, ontoggle: (e) => { open = e.target.open; } }, h("summary", { class: "small" }, fresh.length ? `What is new since ${since}` : `What is new in ${own.now}`), fresh.length ? h("div", { class: "muted small" }, own.now) : "", list(own.news), older(fresh), gone.length ? h("details", { open: before, ontoggle: (e) => { e.stopPropagation(); before = e.target.open; } }, h("summary", { class: "small" }, "Versions before"), older(gone)) : ""),
    wanted ? h("div", { class: "small", role: "status" }, share < 1 ? `Downloading ${wanted}: ${Math.round(share * 100)}%` : `${wanted} is here and is being unpacked. Then Symphony restarts by itself, about half a minute.`, h("div", { class: "bar steady", role: "progressbar", "aria-valuenow": Math.round(share * 100) }, h("div", { style: `width:${Math.max(3, share * 100)}%` }))) : own.said ? h("div", { class: "muted small" }, own.said) : ""];
  box.replaceChildren(h("div", { class: "perm-card" },
    h("div", { class: "row update-top" }, button("Look for new versions", look), h("span", { class: "muted small grow" }, st.text || tell || when), open_ > 1 && !st.text && !wanted && !all ? button(`Install all ${open_}`, () => { all = true; send({ all: true })(); }, "primary") : "", h("span", { class: "muted small" }, "Auto-update")),
    ...mine, ...st.parts.map((p) => line(p.name, p.now, stands(p), [p.id === "ffmpeg" && !st.text ? button("Remove", movie("remove")) : "", p.back ? button(`Go back to ${p.back}`, send({ back: p.id })) : "", p.open && !st.text ? button("Install", send({ get: p.id }), "primary") : ""], alone(p.alone, (on) => ({ alone: { id: p.id, on } }), p.name))),
    film && !st.parts.some((p) => p.id === "ffmpeg") ? line("ffmpeg (videos)", film.tag || "", film.running ? film.text : film.error || (film.ready ? "It was on this PC already, that one is used" : `Not here. Measures, cuts and joins videos. Free (GPLv3), about ${film.mb} MB, from ${film.from}`), film.running ? button("Stop", movie("stop")) : film.ready ? "" : button("Get ffmpeg", movie("get")), "") : "",
    earlier()));
}

/** What was said about updates and models lately. To be read, nothing to click away (his word 12-31 22:21); what is wrong now stands at the part itself. */
let told = false;
function earlier() {
  const rows = st.news.filter((n) => !/^Symphony \S+ is out/.test(n.text));
  return rows.length ? h("details", { class: "small update-news", open: told, ontoggle: (e) => { told = e.target.open; } }, h("summary", {}, `Messages of the last days (${rows.length})`), h("ul", {}, [...rows].reverse().map((n) => h("li", {}, n.at ? h("span", { class: "muted" }, `${new Date(n.at * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}  `) : "", n.text)))) : "";
}
