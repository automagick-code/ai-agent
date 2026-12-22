// Pieces page, top: "What should it do?" and "Change something": the model lays the pieces (web/api_lay.py) while the page waits.
import { api, h, $ } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, changed, current, draw, end } from "./pieces.js";

let lay = null, bad = "", badFor = null, timer = null, reply = "";
const line = () => `${lay.change ? "Changing the workflow" : "Laying the pieces"}… ${lay.seconds} s. It can take a minute or two.`;

async function start(body) {
  bad = "";
  try { lay = await api("/api/pieces/lay", body); if (lay.running) watch(); else lay = null; } catch (e) { bad = e.message; }
  draw();
}
export async function resume() {                      // the page was opened again while the model is still at it
  if (lay?.running) return;
  try { const d = await api("/api/pieces/lay"); if (d.running) { lay = d; watch(); } } catch { /* nothing runs */ }
}
function watch() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!lay) return;
    const mine = lay.id;
    try {
      const d = await api("/api/pieces/lay");
      if (!lay || lay.id !== mine) return;
      if (d.id !== mine) { lay = null; draw(); return; }
      lay = d;
    } catch { watch(); return; }
    if (lay.running) { const el = $("pzLay"); if (el) el.textContent = line(); watch(); return; }
    const d = lay;
    lay = null;
    if (d.card) take(d); else { bad = d.error; draw(); }
  }, 1000);
}
function take({ card, change }) {
  S.undo = S.flow.rows.length ? structuredClone(S.flow) : null;
  const f = S.flow, keep = change && f.name;
  S.flow = { ...f, name: keep ? f.name : card.name || "", shown: keep ? f.shown : undefined, about: card.about || f.about, words: change ? f.words : (card.words || []).join(", "), given: change ? f.given : {}, rows: card.do.chain.map(L.toRow) };
  if (change) reply = "";
  S.edit = null;
  S.spot = end();
  changed(change ? "Changed." : "The pieces are laid.").then(() => { S.said = change ? "Changed. Look at the steps below." : "Here it is. Change any step below, or run it now."; draw(); });
}
export function undo() { S.flow = S.undo; S.undo = null; S.spot = end(); changed("Undone."); }

export function askBox() {
  const have = S.flow.rows.length > 0;
  if (badFor !== have) { bad = badFor === null ? bad : ""; badFor = have; }      // said about the other box
  const text = h("textarea", { class: have ? "" : "big", rows: have ? "1" : "3", "data-k": have ? "reply" : "wish", "aria-label": have ? "Change something" : "What should it do?",
    placeholder: have ? "For example: ask me before it writes the file" : "For example: find the best price for something I name, write it in a file, and tell me when it is done" });
  text.value = have ? reply : S.flow.wish || "";
  const button = h("button", { type: "button", class: "btn primary", "data-k": "lay", onclick: () => go() }, have ? "Change it" : "Lay the pieces for me");
  const ready = () => { button.disabled = !!lay || text.value.trim().length < 5; };
  text.oninput = () => { if (have) reply = text.value; else S.flow.wish = text.value; ready(); };
  text.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!button.disabled) go(); } };
  const go = () => start(have ? { card: current(), reply: text.value, wish: S.flow.wish || "" } : { wish: text.value });
  ready();
  return h("div", { class: "pz-ask" + (have ? " small-ask" : "") }, h("label", {}, h("b", {}, have ? "Change something" : "What should it do?"), text), h("div", { class: "row" }, button,
    lay?.running ? [h("span", { class: "pz-spin", "aria-hidden": "true" }), h("span", { id: "pzLay", class: "small", role: "status" }, line()), h("button", { type: "button", class: "btn small", onclick: () => start({ stop: true }) }, "Stop")]
      : have ? "" : h("span", { class: "muted small" }, "Say it in your own words. The model picks the pieces and puts them in order.")),
  bad ? h("div", { class: "pz-bad small", role: "alert" }, bad) : "");
}
