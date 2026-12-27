// Page General, part "Updates" (web/api_updates.py). What is new, was updated or went wrong stands here and nowhere else (his word 12-27).
import { api, h } from "./api.js";
import { restart } from "./restart.js";

let box = null, st = null, tell = "", timer = null, wanted = "";      // wanted: the version he pressed Install for; when it is here the app restarts by itself

const button = (text, onclick, more = "") => h("button", { type: "button", class: `btn small ${more}`, onclick }, text);

// ---------- the part on the App page ----------
export function showUpdates(where) { box = where; tell = ""; refresh(); }
export function hideUpdates() { clearTimeout(timer); box = null; }

async function refresh() {
  clearTimeout(timer);
  if (!box) return;
  try { st = await api("/api/updates"); } catch (e) { tell = e.message; }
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

function draw() {
  if (!box || !st) return;
  const row = (p) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, p.name), " ", p.now, h("div", { class: "muted small" }, stands(p))),
    h("div", { class: "row" }, h("label", { class: "small" }, h("input", { type: "checkbox", checked: p.alone, onchange: (e) => send({ alone: { id: p.id, on: e.target.checked } })() }), " Update by itself"),
      p.open && !st.text ? button("Get it", send({ get: p.id }), "primary") : "", p.back ? button(`Go back to ${p.back}`, send({ back: p.id })) : ""));
  const own = st.own, news = (list) => h("ul", { class: "small" }, list.map((n) => h("li", {}, n)));
  const me = own.workshop ? h("div", { class: "card-box" }, h("b", {}, "Symphony workshop"), h("div", { class: "muted small" }, `Version ${own.now} in the making. This copy gets its changes from the builders, not from here.`))
    : h("div", { class: "card-box" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Symphony"), ` ${own.now}`,
      h("div", { class: "muted small" }, own.ready ? `${own.ready} is here and waits for a restart.` : own.found ? `${own.found.version} is out` + (own.bad ? `, but it did not start: ${own.bad}` : "") : "This is the newest"),
      own.found && !own.ready ? news(own.found.news) : h("details", {}, h("summary", { class: "small" }, "What is new in this one"), news(own.news)), wanted ? h("div", { class: "small", role: "status" }, `Downloading ${wanted}: ${own.loaded} MB. Then Symphony restarts by itself, which takes about half a minute.`, h("div", { class: "bar moving" }, h("div", {}))) : own.said ? h("div", { class: "small" }, own.said) : ""),
    h("div", { class: "row" }, h("label", { class: "small" }, h("input", { type: "checkbox", checked: own.alone, onchange: (e) => send({ own: { alone: e.target.checked } })() }), " Update by itself"),
      own.ready ? button("Restart and use it", () => restart(`Putting in version ${own.ready}`), "primary") : own.found && !wanted ? button("Install", () => { wanted = own.found.version; send({ own: "get" })(); }, "primary") : "", own.back && !own.ready ? button(`Go back to ${own.back}`, send({ own: "back" })) : "", button("Look now", send({ own: "look" }, "Looking…")))));
  const when = st.looked ? `Last looked: ${new Date(st.looked * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}. ` : "";
  const news_ = st.news.map((n) => h("div", { class: "row small" }, h("span", { class: "grow" }, n.text), n.back ? button("Go back", send({ back: n.part })) : "", button("OK", send({ seen: n.id }))));
  box.replaceChildren(me, news_.length ? h("div", { class: "card-box" }, news_) : "", h("div", { class: "card-box" }, h("div", { class: "muted small" }, `${when}Once a day the newest version is fetched while everything goes on. The next start of the app uses it. Your settings are fitted to it, and the old version stays.`),
    st.parts.map(row), h("div", { class: "row" }, button("Check now", send({ check: true }, "Looking…")), h("span", { class: "small" }, st.text || tell)),
    h("div", { class: "muted small" }, "Never changed by itself: ", st.shown.map((s) => `${s.name}: ${s.now}`).join(" · "))));
}
