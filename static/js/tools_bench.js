// Tools page, tab "Bench": the tests with the loaded model (web/api_bench.py runs them, tasks/stack_try.py and chat_try.py are the tests).
import { api, h } from "./api.js";
import { render } from "./md.js";

// what is worth starting by hand; the other jobs are for the developer, who starts them through a file
const TESTS = [
  ["chat", "small_talk", "Small talk", "Three ordinary messages. A few minutes at most."],
  ["chat", "files", "Questions about files", "Two questions, nothing may be changed."],
  ["chat", "wishes", "Three wishes", "A small job, a question while it works, and a correction afterwards."],
  ["chat", "steps", "Five steps", "Does it do them in order, and does it still know what it did?"],
  ["stack", "twelve", "A list of twelve things", "Long. One of the twelve hides a harder problem. Stops after 25 minutes."],
  ["stack", "dry_ghidra", "Taking a program apart", "Long. Everything is acted, nothing is really installed. Stops after 25 minutes."],
  ["guard", "all", "The security bot", "Fifty ways to say yes, no or perhaps. Does it ask you when it should? Nothing is run. A few minutes."],
];
let st = null, timer = null;

export function benchTab(redraw, tell) {
  if (!st) { refresh(redraw, tell); return [h("p", { class: "muted small" }, "Loading…")]; }
  if (st.running) watch(redraw, tell);
  const send = async (path, body) => {
    try { await api(path, body); tell(""); } catch (e) { tell(e.message, true); return; }
    await refresh(redraw, tell);
  };
  const button = (text, onclick, disabled = false) => h("button", { class: "btn", type: "button", onclick, disabled }, text);
  const row = (title, about, side) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, title), h("div", { class: "muted small" }, about)), side);
  const list = TESTS.filter(([part, name]) => (st.tests[part] || []).includes(name)).map(([part, name, title, about]) =>
    row(title, about, button("Start", () => send("/api/bench/start", { part, only: [name] }), st.running)));
  const keep = h("div", { class: "perm-card" }, row("Keep testing", "One test after the other, round and round, until you switch it off. It works without Claude and without this page. When you write in a chat the test is broken off, and it goes on when you have not used the model for five minutes.",
      button(st.keep.on ? "Stop testing" : "Keep testing", () => send("/api/bench/keep", { on: !st.keep.on }))),
    st.keep.on && st.keep.why ? h("div", { class: "muted small" }, `Waits: ${st.keep.why}.`) : "",
    st.keep.last.length ? h("details", {}, h("summary", { class: "small" }, `The last results (${st.keep.count} in all)`), st.keep.last.map(([when, name, right, how, min, wrong]) => h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, name.replace(/^ev_/, "").replaceAll("_", " ")), `  ${when} · ${right} right · ${how} · ${min} min`, wrong && wrong !== "nothing" ? h("div", { class: "muted" }, `Not right: ${wrong}`) : "")))) : "");
  return [keep, h("div", { class: "perm-card" },
    h("p", { class: "small" }, "These show whether the loaded model keeps its place in a job. They work in a practice folder of their own; your files and settings are not touched. Leave the app open, and don't chat meanwhile."),
    st.running ? row(`Running: ${st.now}`, st.stop ? "Stopping…" : "", button("Stop", () => send("/api/bench/stop", {}), st.stop)) : "", ...list,
    st.error ? h("p", { class: "warn" }, st.error) : ""),
  h("div", { class: "perm-card readme" }, h("div", { class: "muted small" }, st.folder ? `Last result, in ${st.folder}` : "No results yet."), ...render(st.summary || ""))];
}

async function refresh(redraw, tell) {
  try { st = await api("/api/bench"); } catch (e) { tell(e.message, true); return; }
  redraw();
}

function watch(redraw, tell) {
  clearTimeout(timer);
  timer = setTimeout(() => { if (document.querySelector("#view-tools .tools-tabs")) refresh(redraw, tell); }, 5000);     // the page was left: stop asking
}
