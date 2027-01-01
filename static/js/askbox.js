// The box "It needs your yes" (core/approvals.py), in the chat and in the window "Waiting for you": why it wants this, and Allow or Deny, with words of his if he likes.
import { api, h } from "./api.js";

const typed = new Map(), told = new Map(), opened = new Set();            // question -> what he typed, and what the model said to "Why?": it stays when the box is drawn anew

/** x: {id, summary, detail, reason, tall, switch}; answer(ok, note, change, keep, later). switch: it hangs on a permission that is off, so he can allow it for good (his word 01-01 13:25). */
export function askBox(x, answer, more = {}) {
  let done = false, line = null;
  const go = (ok, change = false, keep = "", later = false) => { if (done) return; done = true; const note = (typed.get(x.id) || "").trim(); typed.delete(x.id); told.delete(x.id); opened.delete(x.id); answer(ok, note, change, keep, later); };
  const but = (label, act, look = "", title = "") => h("button", { type: "button", class: `btn small${look}`, disabled: more.off, title, "data-w": (more.key || x.id) + label, onclick: act }, label);
  const said = h("div", { class: "ask-why", role: "status" });
  const why = but("Ask it why", async () => {
    const own = (typed.get(x.id) || "").trim();      // what stands in the box is what it answers
    why.disabled = true; told.set(x.id, "It is thinking about that\u2026"); show();
    try { told.set(x.id, (await api("/api/agent/why", { id: x.id, ask: own })).text || "It gave no reason."); } catch (e) { told.set(x.id, e.message); }
    why.disabled = false; show();
  });
  const instead = but("Send only this", () => go(false, true), "", "It is not done. The model reads your words and does it your way.");
  line = h("textarea", { rows: 2, class: "ask-note", placeholder: "Do it another way, explain it better, never ask about this\u2026", "aria-label": "Your words to the model", oninput: () => { typed.set(x.id, line.value); show(); } });
  line.value = typed.get(x.id) || "";
  const words = h("details", { class: "ask-words", open: opened.has(x.id), ontoggle: () => { if (words.open) { opened.add(x.id); line.focus({ preventScroll: true }); } else opened.delete(x.id); } }, h("summary", { class: "small" }, "Say something with it"), line, h("div", { class: "row" }, instead, why));
  const show = () => {
    said.textContent = told.get(x.id) || ""; said.classList.toggle("hidden", !said.textContent);
    instead.disabled = !line.value.trim();
    line.style.height = "auto"; if (line.scrollHeight) line.style.height = `${Math.min(line.scrollHeight + 2, 140)}px`;
  };
  show();
  const row = h("div", { class: "row ask-row" }, but(x.switch ? "Once" : "Allow", () => go(true), " primary"),
    x.switch ? [but("In this project", () => go(true, false, "project"), "", "Exactly this, whenever it comes up in this project"), but("Always", () => go(true, false, "always"), "", "Exactly this, everywhere. It is listed under Security, Permissions.")] : "",
    but("No", () => go(false)), x.switch ? but("Later", () => go(false, false, "", true), "", "It goes on without this. The question waits for you under \"Waiting for you\".") : "", more.tail || "");
  return h("div", { class: "ask-card" }, more.head || "", h("b", {}, x.summary), x.detail ? h("pre", { class: x.tall ? "tall" : "" }, x.detail) : "", x.reason ? h("div", { class: "small ask-reason" }, h("span", { class: "muted" }, "It says: "), x.reason) : "", said, row, words);
}
