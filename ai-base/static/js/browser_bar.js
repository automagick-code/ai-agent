// The bar at the top while he works in the agent's browser himself, and the question whether to keep a login he used there (core/by_hand.py). It never gets the password.
import { api, h } from "./api.js";

let shown = "", busy = false, told = "";

export function init() {
  const box = h("div", { id: "browserBar", role: "status" });
  document.body.append(box);
  const look = async () => {
    if (busy || document.hidden) return;
    try { draw(box, await api("/api/browser/bar"), look); } catch { /* the app is closing or restarting */ }
  };
  setInterval(look, 3000);
  document.addEventListener("visibilitychange", look);       // he comes back from the other window
  look();
}

function draw(box, now, look) {
  const key = JSON.stringify([now, told]);
  if (key === shown) return;                                  // do not draw over a name he is correcting
  shown = key;
  const send = async (body) => {
    busy = true;
    try { told = (await api("/api/browser", body)).said || ""; } catch (e) { told = e.message; }
    busy = false;
    look();
    const mine = told;
    setTimeout(() => { if (told === mine) { told = ""; look(); } }, 6000);
  };
  const button = (label, onclick, first) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), onclick }, label);
  const rows = now.offers.map((o) => {
    const user = h("input", { value: o.user, "aria-label": "User name", placeholder: "User name", autocomplete: "off" });
    return h("div", { class: "card-box row" }, h("b", {}, "Keep this login for the agent?"), h("span", {}, o.host), user, button("Keep it", () => send({ keep: { id: o.id, yes: true, user: user.value } }), true), button("No", () => send({ keep: { id: o.id, yes: false } })));
  });
  if (now.hand) rows.push(h("div", { class: "card-box row" }, h("span", {}, "You are working in the agent's browser. The model waits."), button("I am done", () => send({ done: true }), true)));
  if (told) rows.push(h("div", { class: "card-box small" }, told));
  box.replaceChildren(...rows);
}
