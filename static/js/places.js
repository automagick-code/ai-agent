// Page "Web search": the places it searches, in their order (core/search_chain.py). The first that answers counts. A click on one opens what can be set for it.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { needFlows } from "./flow_pick.js";
import { toggle } from "./opts.js";

let d = null;
export const forgetPlaces = () => { d = null; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const usualFlow = "none";

/** p: a place, or null for a new one. save(body) gives an error text or "". */
function openPlace(p, save, redraw) {
  const now = { name: p?.name || "", url: p?.own && p.own !== "a job flow" ? p.own : "", flow: p?.flow || "", gap: p?.gap || "", visible: Boolean(p?.visible) }, note = h("p", { class: "warn hidden", role: "status" });
  const box = h("dialog", { class: "mem-dialog small-dialog" }), input = (key, hint, type = "text") => h("input", { type, value: now[key], placeholder: hint, "aria-label": hint, autocomplete: "off", min: 0, max: 300, oninput: (e) => { now[key] = e.target.value; } });
  const field = (label, help, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, label), h("div", { class: "muted small" }, help)), control), names = needFlows(redraw)?.names || [];
  const keep = async () => { const wrong = await save(p ? { set: now } : { add: now }); if (wrong) { note.textContent = wrong; note.classList.remove("hidden"); } else box.close(); };
  box.append(h("div", { class: "row" }, h("h2", { class: "grow" }, p ? p.name : "Add a place"), button("Close", () => box.close())), note,
    p ? "" : field("Name", "How it is called in the list.", input("name", "Name")),
    !p || p.own ? field("Address", "A SearXNG: its plain address. Any other search page: its address with {q} where the words go, such as https://example.com/search?q={q}. Empty: the place is only a job flow, and the model does the search itself, that way.", input("url", "https://\u2026")) : "",
    field("Job flow", p?.own === "a job flow" ? "The model does the search this way." : "What the model does with results from here, for example: open the first three, take only pages of this year. Flows are written under Jobs, Job flows.", h("select", { "aria-label": "Job flow", onchange: (e) => { now.flow = e.target.value; } }, h("option", { value: "" }, names.length ? usualFlow : "none (make one under Jobs)"), names.map((n) => h("option", { value: n, selected: n === now.flow }, n)))),
    p?.browser ? field("Show the browser window", "On: you see the window while it searches; it closes by itself. Off: it stays hidden. A browser of the app's own, without your logins.", toggle(now.visible, (v) => { now.visible = v; }, "Show the browser window")) : "",
    p ? field("Seconds between two searches", "Empty = usual. More when it says \"too many requests\".", input("gap", "usual", "number")) : "",
    h("div", { class: "row ask-buttons" }, p?.own ? button("Remove", async () => { if (await ask(`Remove ${p.name}?`)) { await save({ drop: p.name }); box.close(); } }) : "", button(p ? "Save" : "Add", keep, "primary")));
  box.onclose = () => { box.remove(); redraw(); };
  document.body.append(box);
  box.showModal();
}

export function placesBox(redraw, tell) {
  const save = async (body) => { try { d = await api("/api/search-places", body); return ""; } catch (e) { return e.message; } };
  const send = async (body) => { const wrong = await save(body); tell(wrong, Boolean(wrong)); };
  needFlows(redraw);
  if (!d) { api("/api/search-places").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const names = d.places.map((p) => p.name), move = (i, by) => { const order = [...names]; [order[i], order[i + by]] = [order[i + by], order[i]]; send({ order }); };
  const says = (p) => [p.rests ? `Resting until ${new Date(p.rests * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "", p.own, p.browser ? (p.visible ? "Brave Search, in a window you see" : "Brave Search, in a hidden browser") : "", p.flow ? `job flow "${p.flow}"` : "", p.gap ? `${p.gap} seconds between searches` : ""].filter(Boolean).join(" \u00b7 ");
  const one = (p, i) => h("div", { class: "perm-row" + (p.on ? "" : " off") }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link place-name", title: "Set up this place", onclick: () => openPlace(p, save, redraw) }, `${i + 1}. ${p.name}`), h("div", { class: "muted small" }, says(p))),
    h("span", { class: "answer-wrap" }, button("Set up", () => openPlace(p, save, redraw)), button("\u2191", () => i && move(i, -1), i ? "" : "ghost"), button("\u2193", () => i < names.length - 1 && move(i, 1), i < names.length - 1 ? "" : "ghost"), toggle(p.on, (on) => send({ name: p.name, on }), `Search with ${p.name}`)));
  return [h("div", { class: "page-head tools-head" }, h("h1", {}, "Where it searches"), h("span", { class: "answer-wrap" }, button("Usual order", () => send({ usual: true })), button("Add", () => openPlace(null, save, redraw), "primary"))),
    h("p", { class: "muted small" }, "One after the other until one answers. One that fails rests for a while. The five free services take turns as long as you do not change the order. Your own keys for Tavily and Brave Search stand under General, Keys."),
    h("div", { class: "perm-card" }, d.places.map(one))];
}
