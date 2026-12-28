// The app's own text of a role: readable, changed here, put back with one click (core/role_texts.py). What he types stays while the page is drawn again.
import { api, h } from "./api.js";
import { info } from "./opts.js";

const typed = {};                                       // id -> what he wrote and did not save yet
export const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
export const area = (value, rows, label, put, placeholder = "") => { const t = h("textarea", { rows, "aria-label": label, placeholder, style: "width:100%", oninput: (e) => put(e.target.value) }); t.value = value || ""; return t; };

/** d: what /api/role-cards says. send(body): false = refused. open: not folded. */
export function ownText(d, id, { send, tell, title, help, open = false, rows = 12, more = [] }) {
  const t = d.own_texts[id];
  if (!t) return "";
  const save = async (text, said) => { if (await send({ op: "text", id, text })) { delete typed[id]; tell(said); } };
  const box = t.fixed ? h("pre", { style: "white-space:pre-wrap" }, t.text) : area(typed[id] ?? t.text, rows, title, (v) => { typed[id] = v; });
  const body = [box, h("div", { class: "row wrap" }, t.fixed ? h("span", { class: "muted small" }, "This text can not be changed: the app reads the plan back in exactly this form. Add your words above.") : [button("Save", () => save(typed[id] ?? t.text, "Saved. New messages count."), "primary"), t.changed || typed[id] != null ? button("Restore the original", () => save("", "The original is back.")) : ""], more)];
  return open ? h("div", { class: "perm-card pad" }, body) : h("details", { class: "perm-card", open: typed[id] != null }, h("summary", {}, title, h("span", { class: "muted small" }, t.changed ? "  changed by you" : ""), help ? info(help) : ""), h("div", { class: "pad-y" }, body));
}

/** What a new chat begins with, Main and notes together. */
export function preview() {
  const box = h("pre", { class: "hidden" });
  return [button("Preview what the model receives", async () => { try { box.textContent = (await api("/api/prompt/preview")).text || "(empty)"; } catch (e) { box.textContent = e.message; } box.classList.toggle("hidden"); }), box];
}
