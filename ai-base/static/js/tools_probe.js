// Tools page, tab "Bench", part Probe: one saved prompt sent to the model many times, counting what it does (tasks/probe.py).
import { api, h } from "./api.js";
import { render } from "./md.js";

let st = null, timer = null;
const form = { set: "", runs: 10 };

export function probeCard(redraw, tell) {
  if (!st) { refresh(redraw, tell); return h("p", { class: "muted small" }, "Loading the probes…"); }
  if (!form.set && st.sets.length) form.set = st.sets[0];
  if (st.running) watch(redraw, tell);
  const pick = h("select", { onchange: (e) => { form.set = e.target.value; } },
    st.sets.map((s) => h("option", { value: s, selected: s === form.set }, s)));
  const runs = h("input", { type: "number", min: 1, max: 50, value: form.runs, class: "small", style: "width:5em",
    onchange: (e) => { form.runs = Number(e.target.value); } });
  const go = async () => { try { st = await api("/api/probe/start", form); tell(""); watch(redraw, tell); } catch (e) { tell(e.message, true); } };
  const halt = async () => { try { st = await api("/api/probe/stop", {}); redraw(); } catch (e) { tell(e.message, true); } };
  const top = st.running
    ? h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Probe running"), h("div", { class: "muted small" }, st.now)),
        h("button", { class: "btn", type: "button", onclick: halt, disabled: st.stop }, "Stop"))
    : h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Probe"),
        h("div", { class: "muted small" }, "Sends one saved moment of a run to the model again and again, with small changes, and counts what it does next."),
        h("div", { class: "row" }, h("span", { class: "small" }, "Set "), pick, h("span", { class: "small" }, " Runs per variant "), runs)),
      h("button", { class: "btn", type: "button", onclick: go, disabled: !st.sets.length }, "Start probe"));
  return h("div", { class: "perm-card" }, top, st.error ? h("p", { class: "warn" }, st.error) : "",
    st.summary ? h("div", { class: "readme" }, h("div", { class: "muted small" }, st.folder), ...render(st.summary)) : "");
}

async function refresh(redraw, tell) {
  try { st = await api("/api/probe"); } catch (e) { tell(e.message, true); return; }
  redraw();
}

function watch(redraw, tell) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!document.querySelector("#view-tools .tools-tabs")) return;
    await refresh(redraw, tell);
    if (st && st.running) watch(redraw, tell);
  }, 5000);
}
