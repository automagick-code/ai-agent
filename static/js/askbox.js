// The box "It needs your yes" (core/approvals.py), in the chat and in the window "Waiting for you": why it wants this, and Allow or Deny, with words of his if he likes.
import { api, h } from "./api.js";

const typed = new Map(), told = new Map();            // question -> what he typed, and what the model said to "Why?": it stays when the box is drawn anew

/** x: {id, summary, detail, reason, tall}; answer(ok, note, change). */
export function askBox(x, answer, more = {}) {
  let done = false;
  const go = (ok, change = false) => { if (done) return; done = true; const note = (typed.get(x.id) || "").trim(); typed.delete(x.id); told.delete(x.id); answer(ok, note, change); };
  const but = (label, act, look = "") => h("button", { type: "button", class: `btn small${look}`, disabled: more.off, "data-w": (more.key || x.id) + label, onclick: act }, label);
  const yes = but("Allow", () => go(true), " primary"), no = but("Deny", () => go(false)), change = but("Change it first", () => go(false, true)), said = h("div", { class: "ask-why", role: "status" });
  const why = but("Why?", async () => {
    const ask = (typed.get(x.id) || "").trim(), own = /\?\s*$/.test(ask) ? ask : "";      // a question in the line is what it answers
    why.disabled = true; told.set(x.id, "It is thinking about that\u2026"); show();
    try { told.set(x.id, (await api("/api/agent/why", { id: x.id, ask: own })).text || "It gave no reason."); if (own) { typed.delete(x.id); line.value = ""; } } catch (e) { told.set(x.id, e.message); }
    why.disabled = false; show();
  });
  const line = h("textarea", { rows: 1, class: "ask-note", placeholder: "Say something with it, or ask (optional)", "aria-label": "Your words with the answer", oninput: () => { typed.set(x.id, line.value); show(); } });
  line.value = typed.get(x.id) || "";
  const show = () => {
    const text = line.value.trim();
    said.textContent = told.get(x.id) || ""; said.classList.toggle("hidden", !said.textContent);
    change.classList.toggle("hidden", !text); yes.textContent = text ? "Allow, and tell it this" : "Allow"; no.textContent = text ? "Deny, and tell it this" : "Deny"; why.textContent = /\?$/.test(text) ? "Ask it" : "Why?";
    line.style.height = "auto"; if (line.scrollHeight) line.style.height = `${Math.min(line.scrollHeight + 2, 140)}px`;
    if (line.isConnected) line.nextElementSibling.scrollIntoView({ block: "nearest" });      // the buttons stay in sight when it grows
  };
  show();
  const row = h("div", { class: "row ask-row" }, yes, change, no, why, more.tail || ""), box = h("div", { class: "ask-card" }, more.head || "", h("b", {}, x.summary), x.detail ? h("pre", { class: x.tall ? "tall" : "" }, x.detail) : "", x.reason ? h("div", { class: "muted small ask-reason" }, `It says: ${x.reason}`) : "", said, line, row);
  return box;
}
