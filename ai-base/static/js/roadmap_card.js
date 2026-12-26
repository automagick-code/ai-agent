// The window of one item of the roadmap: his words, notes, how it stands, and what he can do with it. Called by roadmap.js.
import { h } from "./api.js";
import { stands } from "./roadmap.js";

let box = null, id = null, more = null, name = null;      // more, name: what he is typing
export function close() { box?.remove(); box = null; id = null; more = name = null; }

export function open(item, tools) {
  close();
  id = item;
  box = h("dialog", { class: "dialog road-dialog", "aria-label": "Item of the roadmap" });
  box.addEventListener("cancel", close);
  document.body.append(box);
  draw(tools);
  box.showModal();
}

/** The list was drawn anew. While he types here nothing changes. */
export function again(tools) { if (box && more === null && name === null) draw(tools); }

function draw(tools) {
  const i = tools.item(id);
  if (!i) return close();
  const act = async (body) => { await tools.send({ item: i.id, ...body }); if (box) draw(tools); };
  const button = (text, run, main = false) => h("button", { type: "button", class: "btn small" + (main ? " primary" : ""), onclick: run }, text);
  const day = (at) => new Date(at * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
  const work = async () => { if (await tools.work(i)) close(); else if (box) draw(tools); };
  const typed = (value, set, save) => { const field = h("textarea", { rows: 3, class: "note-box", oninput: () => set(field.value) }); field.value = value;
    return h("div", {}, field, h("div", { class: "row" }, button("Save", async () => { const text = field.value.trim(); if (!text || await tools.send({ item: i.id, ...save(text) })) set(null); if (box) draw(tools); }, true), button("Cancel", () => { set(null); draw(tools); }))); };
  const isOpen = i.state === "idea" || i.state === "working";
  box.replaceChildren(...[
    name === null ? h("h3", {}, i.name, " ", h("button", { type: "button", class: "link small", onclick: () => { name = i.name; draw(tools); } }, "rename")) : typed(name, (v) => { name = v; }, (text) => ({ do: "name", name: text })),
    h("div", { class: "muted small" }, stands(i), i.plan?.next && !i.ended ? `. Next: ${i.plan.next}` : ""),
    h("h4", {}, "Your words"), i.words.map((w) => h("div", { class: "road-words" }, w)),
    more === null ? h("button", { type: "button", class: "plan-link", onclick: () => { more = ""; draw(tools); } }, "+ Add to it") : typed(more, (v) => { more = v; }, (text) => ({ do: "words", text })),
    i.notes.length ? [h("h4", {}, "Notes since"), h("ul", { class: "project-kept" }, i.notes.map((n) => h("li", {}, n.text, h("span", { class: "muted small" }, ` ${day(n.at)}`))))] : "",
    tools.trouble() ? h("div", { class: "warn small", role: "alert" }, tools.trouble()) : "",
    h("div", { class: "row road-buttons" },
      isOpen ? button(i.plan?.open ? "Go to its chat" : i.state === "working" ? "Work on it again" : "Work on this", work, !i.ended) : button("Back on the list", () => act({ do: "state", state: "idea" }), true),
      isOpen ? button("It is done", () => act({ do: "state", state: "done" }), i.ended) : "", isOpen ? button("Drop it", () => act({ do: "state", state: "dropped" })) : "",
      isOpen ? button("↑ Earlier", () => act({ do: "up" })) : "", isOpen ? button("↓ Later", () => act({ do: "down" })) : "", button("Close", close)),
  ].flat(2).filter(Boolean));
}
