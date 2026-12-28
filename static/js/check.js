// Page General, "Check Symphony" (core/selfcheck.py): does every part work on this PC?
import { api, h } from "./api.js";
import { row } from "./opts.js";

const SIGN = { ok: "\u2713", "not here": "\u2013", WRONG: "\u2715" };

export function checkCard() {
  const rows = h("div"), said = h("span", { class: "muted small", role: "status" }), go = h("button", { type: "button", class: "btn small" }, "Check now"), copy = h("button", { type: "button", class: "btn small hidden" }, "Copy the report");
  const box = h("div", {}, h("h1", {}, "Check Symphony"), h("div", { class: "perm-card" }, row("Does everything work here?", "Goes through every part: windows, listening, reading aloud, passwords, programs, all pages. Nothing is opened, clicked, played or sent. The report holds no titles or texts of yours, so you can give it to a helper.", h("span", { class: "answer-wrap" }, said, copy, go)), rows));
  const draw = (d) => {
    const bad = d.rows.filter((r) => r.how === "WRONG").length;
    said.textContent = d.running ? `Looking: ${d.what}` : d.rows.length ? `${d.at}: ${bad ? `${bad} not right` : "all right"}` : "";
    go.disabled = d.running; copy.classList.toggle("hidden", d.running || !d.rows.length);
    rows.replaceChildren(...d.rows.map((r) => h("div", { class: r.how === "WRONG" ? "warn small" : "muted small", style: "padding:3px 0" }, `${SIGN[r.how]} ${r.part}: ${r.how === "ok" ? "" : r.how === "WRONG" ? "" : "not set up, "}${r.what}`)));
    copy.onclick = async () => { await navigator.clipboard.writeText([`Symphony check ${d.at}, ${d.system}`, ...d.rows.map((r) => `${r.how} | ${r.part} | ${r.what} | ${r.seconds} s`)].join("\n")); said.textContent = "Copied"; };
  };
  const look = async () => { const d = await api("/api/selfcheck"); draw(d); if (d.running && box.isConnected) setTimeout(look, 700); };
  go.onclick = async () => { draw(await api("/api/selfcheck", {})); setTimeout(look, 500); };
  api("/api/selfcheck").then((d) => { if (d.rows.length || d.running) { draw(d); if (d.running) look(); } }).catch(() => {});
  return box;
}
