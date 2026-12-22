// Tools page, tab "Bench": run the test bench from here (tasks/bench.py does the tests and the scoring, web/api_bench.py runs them).
import { api, h } from "./api.js";
import { render } from "./md.js";
import { probeCard } from "./tools_probe.js";

let st = null, timer = null, pick = null;
const form = { runs: 1, mode: "driver", minutes: 40 };

export function benchTab(redraw, tell) {
  if (!st) { refresh(redraw, tell); return [h("p", { class: "muted small" }, "Loading…")]; }
  const groups = st.groups || {};
  if (!pick) pick = new Set(st.tests.filter((t) => groups[t] !== "regression" && groups[t] !== "basic"));
  if (st.running) watch(redraw, tell);
  const num = (key, lo, hi) => h("input", { type: "number", min: lo, max: hi, value: form[key], class: "small", style: "width:5em",
    onchange: (e) => { form[key] = Number(e.target.value); } });
  const modes = h("select", { onchange: (e) => { form.mode = e.target.value; } },
    [["driver", "the app drives"]].map(([v, t]) => h("option", { value: v, selected: v === form.mode }, t)));
  const only = (g) => h("button", { class: "btn small", type: "button", style: "margin-right:.5em",
    onclick: () => { pick = new Set(st.tests.filter((t) => !g || groups[t] === g)); redraw(); } }, g || "all");
  const tests = [h("span", { class: "small" }, "Pick: "), only("basic"), only("hard"), only("jobs"), only("odd"), only("fail"), only("web"), only("chain"), only("memory"), only("regression"), only(""), h("br")].concat(st.tests.map((t) => h("label", { class: "small", style: "margin-right:1em" },
    h("input", { type: "checkbox", checked: pick.has(t), onchange: (e) => { e.target.checked ? pick.add(t) : pick.delete(t); } }), " " + t + (groups[t] ? ` (${groups[t]})` : ""))));
  const go = async () => {
    try { st = await api("/api/bench/start", { tests: [...pick], ...form }); tell(""); watch(redraw, tell); } catch (e) { tell(e.message, true); }
  };
  const halt = async () => { try { st = await api("/api/bench/stop", {}); redraw(); } catch (e) { tell(e.message, true); } };
  const top = st.running
    ? h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, `Running: ${st.done} of ${st.total} done`),
        h("div", { class: "muted small" }, st.now + (st.stop ? " (stopping after this run)" : ""))),
      h("button", { class: "btn", type: "button", onclick: halt, disabled: st.stop }, "Stop"))
    : h("div", { class: "perm-row" }, h("div", { class: "perm-text" },
        h("b", {}, "Run the bench"), h("div", { class: "muted small" }, "Runs each test in a new chat, again and again, and scores every run. "
          + "Leave the app open; it takes about 10 minutes per run. The model must be loaded."),
        h("div", { class: "row" }, h("span", { class: "small" }, "Rounds "), num("runs", 1, 50), h("span", { class: "small" }, " Way "), modes,
          h("span", { class: "small" }, " Minutes per run "), num("minutes", 5, 240)),
        h("div", { class: "row" }, tests)),
      h("button", { class: "btn", type: "button", onclick: go }, "Start"));
  return [probeCard(redraw, tell), h("div", { class: "perm-card" }, top, st.error ? h("p", { class: "warn" }, st.error) : ""),
    st.summary ? h("div", { class: "perm-card readme" }, h("div", { class: "muted small" }, st.folder), ...render(st.summary)) : h("p", { class: "muted small" }, "No results yet.")];
}

async function refresh(redraw, tell) {
  try { st = await api("/api/bench"); } catch (e) { tell(e.message, true); return; }
  redraw();
  if (st.running) watch(redraw, tell);
}

function watch(redraw, tell) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!document.querySelector("#view-tools .tools-tabs")) return;     // the page was left: stop asking
    await refresh(redraw, tell);
  }, 5000);
}
