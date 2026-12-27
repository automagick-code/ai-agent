// Page "Web search": the places it searches, in their order (core/search_chain.py). The first that answers counts.
import { api, h } from "./api.js";

let d = null, name = "", url = "";
export const forgetPlaces = () => { d = null; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function placesBox(redraw, tell) {
  const send = async (body) => { try { d = await api("/api/search-places", body); tell(""); return true; } catch (e) { tell(e.message, true); return false; } };
  if (!d) { api("/api/search-places").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const names = d.places.map((p) => p.name), move = (i, by) => { const order = [...names]; [order[i], order[i + by]] = [order[i + by], order[i]]; send({ order }); };
  const one = (p, i) => h("div", { class: "perm-row" + (p.on ? "" : " off") }, h("div", { class: "perm-text" }, h("b", {}, `${i + 1}. ${p.name}`), h("div", { class: "muted small" }, p.own || (p.rests ? `Resting until ${new Date(p.rests * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}: it said "too many requests" or failed` : ""))),
    h("span", { class: "answer-wrap" }, i ? button("\u2191", () => move(i, -1)) : "", i < names.length - 1 ? button("\u2193", () => move(i, 1)) : "", h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: p.on, onchange: (e) => send({ name: p.name, on: e.target.checked }) }), h("span", {}, "On")),
      p.own ? button("Remove", () => send({ drop: p.name })) : ""));
  const input = (value, hint, put) => h("input", { value, placeholder: hint, "aria-label": hint, autocomplete: "off", oninput: (e) => put(e.target.value) });
  return [h("div", { class: "page-head tools-head" }, h("h1", {}, "Where it searches"), button("Usual order", () => send({ usual: true }))),
    h("p", { class: "muted small" }, "One after the other until one answers. One that fails rests for a while. The five free services take turns as long as you do not change the order. Your own keys for Tavily and Brave Search stand under Outside help, Keys."),
    h("div", { class: "perm-card" }, d.places.map(one)),
    h("div", { class: "perm-card pad" }, h("b", {}, "Add a place"), h("p", { class: "muted small" }, "A SearXNG: its plain address. Any other search page: its address with {q} where the words go, such as https://example.com/search?q={q}"),
      h("div", { class: "row wrap" }, input(name, "Name", (v) => { name = v; }), input(url, "https://\u2026", (v) => { url = v; }), button("Add", async () => { if (await send({ add: { name, url } })) { name = url = ""; redraw(); } }, "primary")))];
}
