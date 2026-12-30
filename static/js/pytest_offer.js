// "Install pytest for this project" (core/pytest_offer.py): once in the chat, when tests could not run without it, and in the window "About this project" as long as it is missing there.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";

/** o: {home, python, own}. done(): after an answer. more: what stands before the buttons. */
export function offerRow(o, { more = "Some tests need pytest, and it is not installed.", no = true, done = () => {} } = {}) {
  const row = h("div", { class: "row wrap small pytest-offer" }), answered = (text) => h("span", { class: "muted", role: "status" }, text);
  if (o.said) { row.append(answered(o.said)); return row; }      // kept with the chat: an old line has no button any more
  const button = (label, onclick, look = "") => h("button", { type: "button", class: "btn small" + look, onclick }, label);
  const send = async (body, busy) => {
    row.replaceChildren(answered(busy));
    try { o.said = (await api("/api/pytest", { home: o.home, ...body })).said; row.replaceChildren(answered(o.said)); done(); }
    catch (e) { row.replaceChildren(h("span", { class: "warn", role: "status" }, e.message), button("Try again", go)); }
  };
  const go = async () => {
    if (!o.own && !await ask(`This project has no Python of its own.\n\npytest would go into this Python, and all projects without one of their own use it:\n\n${o.python}`, "Install it there")) return;
    send({ python: o.python }, "Installing pytest. This can take a minute\u2026");
  };
  row.append(h("span", { class: "muted" }, more), button("Install pytest for this project", go, " primary"), no ? button("No", () => send({ no: true }, "\u2026")) : "");
  return row;
}
