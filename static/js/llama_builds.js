// Model settings: the llama.cpp versions on this PC, and which one is the usual one, for every model that stands on Automatic. A model's own choice stands above it (model_settings.js, showEngine). Newer ones come with the updates.
import { api, h } from "./api.js";
import { askText, choose } from "./dialog.js";
import { row as line } from "./opts.js";

let box = null, st = null, tell = "", ask = null, old = [], timer = null, told = () => {};

export function showBuilds(where, changed = () => {}) { told = changed; box = where; tell = ""; ask = null; refresh(); }
export function hideBuilds() { clearTimeout(timer); box = null; }

async function refresh() {
  clearTimeout(timer);
  if (!box) return;
  try { st = await api("/api/llama"); if (!st.running) old = st.builds.some((b) => b.old) ? (await api("/api/llama/tidy", {})).old : []; } catch (e) { tell = e.message; }
  draw();
  if (box && st?.running) timer = setTimeout(refresh, 1500);
}

const run = (path, body, then) => async () => {
  tell = "";
  try { const r = await api(path, body || {}); if (then) then(r); } catch (e) { tell = e.message; }
  await refresh();
};

const useIt = (b, sure) => run("/api/llama/use", { exe: b.exe, sure }, (r) => { ask = r.ask ? { b, text: r.ask } : null; tell = r.text || ""; if (r.ok) told(); });

async function folder(path) {
  if (path === undefined) {
    try { path = (await api("/api/pick-folder", {})).path; } catch (e) {
      if (!e.message.startsWith("Type")) return;      // cancelled
      path = await askText("Folder for llama.cpp (full path)", st.folder);
    }
    if (!path) return;
  }
  await run("/api/llama/folder", { path }, (r) => { tell = r.text; told(); })();
}

const gb = (n) => `${(n / 1e9).toFixed(1)} GB`, sum = () => old.reduce((n, b) => n + b.bytes, 0), tidy = (body, then) => run("/api/llama/tidy", body, then);
async function removeOld() {
  const list = old;
  if (await choose([h("p", {}, h("b", {}, `Remove these ${list.length} versions?`)), h("ul", {}, list.map((b) => h("li", {}, `${b.name}, ${gb(b.bytes)}`))), h("p", { class: "muted small" }, "They are deleted for good; each can be downloaded again. The others stay.")], [["Cancel", ""], ["Remove", "yes"]]) === "yes") await tidy({ folders: list.map((b) => b.folder) }, (r) => { tell = r.text; told(); })();
}

function draw() {
  if (!box || !st) return;
  const row = (name, about, where, ...right) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, name), about ? h("div", { class: "muted small" }, about) : "", where ? h("div", { class: "muted small builds-where" }, where) : ""), h("span", { class: "answer-wrap" }, right));
  const rows = st.builds.map((b) => row(b.tag, [st.sources[b.source] || "of unknown origin", b.used ? "" : b.why].filter(Boolean).join(" · "), b.folder, st.follows || b.ours || b.why ? "" : h("button", { class: "btn small", type: "button", title: "Its files stay on the disk", onclick: tidy({ hide: b.exe }, told) }, "Take off the list"), b.used ? h("b", { class: "small on-pc" }, "The usual one") : st.follows ? "" : h("button", { class: "btn small", type: "button", onclick: useIt(b, false) }, "Make it the usual one")));
  const here = new Set(st.builds.map((b) => b.source)), get = (id, name) => (here.has(id) ? "" : row(name, st.sources[id], "", h("button", { class: "btn small", type: "button", disabled: st.running, onclick: run("/api/llama/get", { source: id }) }, "Get it")));      // newer ones of what is here come with the updates above
  const path = h("input", { type: "text", class: "path", value: st.path || "", placeholder: "Empty = found by itself", "aria-label": "Path of llama-server", onchange: (e) => run("/api/llama/path", { path: e.target.value }, (r) => { tell = r.text; })() });
  const place = line("Folder", "Where the versions of llama.cpp lie. New ones are downloaded into it. Nothing is moved or deleted when you choose another folder. The workshop uses Symphony's folder, versions and model settings by itself, unless you choose a folder here.",
    h("span", { class: "answer-wrap" }, st.chosen ? h("button", { class: "btn small", type: "button", onclick: () => folder("") }, "Back to the usual folder") : "", h("button", { class: "btn small", type: "button", disabled: st.running, onclick: () => folder() }, "Choose…")));
  place.querySelector(".perm-text")?.append(h("div", { class: "muted small builds-where" }, st.folder + (st.follows ? " (Symphony's)" : "")));
  if (st.follows) { box.replaceChildren(place, ...rows, tell ? h("p", { class: "small" }, tell) : ""); return; }
  box.replaceChildren(place, ...rows, get("official", "llama.cpp, official"), get("unsloth", "llama.cpp, Unsloth"),
    line("Another llama-server", "The full path of llama-server.exe, when it lies somewhere else on this PC. It is then the usual one. Empty: the one that is found by itself. The app never deletes it.", path),
    line("How many to keep", "Of each kind (official, Unsloth) so many of the newest stay. The usual one, one that is chosen for a model, one that runs and the one to go back to always stay too. What the app downloads from now on goes by itself when it is older; one you added yourself is never deleted.",
      h("span", { class: "answer-wrap" }, old.length && !st.running ? h("button", { class: "btn small", type: "button", onclick: removeOld }, `Remove old ones (${old.length}, ${gb(sum())})`) : "", h("input", { type: "number", min: 1, max: 50, value: st.keep, "aria-label": "How many to keep", onchange: (e) => tidy({ keep: e.target.value })() }))),
    ...st.hidden.map((x) => row("Taken off the list", x, "", h("button", { class: "btn small", type: "button", onclick: tidy({ back: x }, told) }, "Put it back"))),
    st.running ? h("div", { class: "row" }, h("span", { class: "small" }, st.text || "Working"), h("button", { class: "btn small", type: "button", onclick: run("/api/llama/stop") }, "Stop")) : "",
    st.done ? h("p", { class: "small" }, st.done) : "", st.error ? h("p", { class: "warn" }, st.error) : "",
    ask ? h("div", {}, h("p", { class: "warn" }, ask.text), h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: useIt(ask.b, true) }, "Use it anyway"),
      h("button", { class: "btn small", type: "button", onclick: () => { ask = null; draw(); } }, "Leave it"))) : "", tell ? h("p", { class: "small" }, tell) : "");
}
