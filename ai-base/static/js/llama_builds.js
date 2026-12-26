// App page, part "llama.cpp": the program that runs the models. Look for a newer build, get it next to the old one, use it, go back.
import { api, h } from "./api.js";

let box = null, st = null, found = {}, tell = "", ask = null, timer = null;

export function showBuilds(where) { box = where; tell = ""; ask = null; refresh(); }
export function hideBuilds() { clearTimeout(timer); box = null; }

async function refresh() {
  clearTimeout(timer);
  if (!box) return;
  try { st = await api("/api/llama"); } catch (e) { tell = e.message; }
  draw();
  if (box && st?.running) timer = setTimeout(refresh, 1500);
}

const run = (path, body, then) => async () => {
  tell = "";
  try { const r = await api(path, body || {}); if (then) then(r); } catch (e) { tell = e.message; }
  await refresh();
};

const useIt = (b, sure) => run("/api/llama/use", { exe: b.exe, sure }, (r) => { ask = r.ask ? { b, text: r.ask } : null; tell = r.text || ""; });

function draw() {
  if (!box || !st) return;
  const rows = st.builds.map((b) => h("div", { class: "row" }, h("b", {}, b.tag), h("span", { class: "muted small" }, " " + (st.sources[b.source] || "build of unknown origin")),
    b.used ? h("span", { class: "small" }, " in use") : h("button", { class: "btn", type: "button", onclick: useIt(b, false) }, "Use this")));
  const look = (id, words) => {
    const f = found[id];
    return h("div", { class: "row" }, h("button", { class: "btn", type: "button", disabled: st.running, onclick: run("/api/llama/look", { source: id }, (r) => { found[id] = r; }) }, words),
      f ? h("span", { class: "small" }, f.here ? ` ${f.tag} of ${f.date}: you have it.` : ` ${f.tag} of ${f.date}, ${f.mb} MB${f.checked ? "" : " (GitHub lists no fingerprint to check it with)"} `) : "",
      f && !f.here ? h("button", { class: "btn primary", type: "button", disabled: st.running, onclick: run("/api/llama/get", { source: id }) }, "Get it") : "");
  };
  box.replaceChildren(h("div", { class: "card-box" }, h("b", {}, "llama.cpp, the program that runs the models"),
    h("div", { class: "muted small" }, "A newer build is put next to the one you have and tried first. Nothing is replaced. Here you choose by hand; what goes by itself stands under Updates."),
    ...rows, look("official", "Look for a newer official build"), look("unsloth", "Look at Unsloth's build"),
    st.running ? h("div", { class: "row" }, h("span", { class: "small" }, st.text || "Working"), h("button", { class: "btn", type: "button", onclick: run("/api/llama/stop") }, "Stop")) : "",
    st.done ? h("p", { class: "small" }, st.done) : "", st.error ? h("p", { class: "warn" }, st.error) : "",
    ask ? h("div", {}, h("p", { class: "warn" }, ask.text), h("button", { class: "btn", type: "button", onclick: useIt(ask.b, true) }, "Use it anyway"),
      h("button", { class: "btn", type: "button", onclick: () => { ask = null; draw(); } }, "Leave it")) : "", tell ? h("p", { class: "small" }, tell) : ""));
}
