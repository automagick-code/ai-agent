// Pieces page, left: the short list of big pieces by group, then the user's own tools and workflows. A click opens a card: what it really does.
import { h } from "./api.js";
import { S, add, draw, open, openTool, drop, newTool } from "./pieces.js";
import { tab } from "./pieces_icons.js";

const WHO = { app: "App", model: "Model", you: "You", both: "App + Model" };
/** What really happens, numbered: who does it and what. A line with "again" is not a step but what happens when it does not work. */
export function insides(lines, before = "", from = 0) {
  let n = from;
  return h("ol", { class: "pz-ins" }, lines.map((l) => {
    if (!l.again) n++;
    return h("li", { class: l.again ? "again" : "" }, h("span", { class: "pz-n" }, l.again ? "↻" : `${before}${n}`), l.who ? h("span", { class: `pz-who w-${l.who}` }, WHO[l.who]) : "",
      h("span", {}, l.text), l.sub ? insides(l.sub, `${before}${n}.`) : "");
  }));
}
const legend = () => h("div", { class: "small pz-legend" }, [["app", "App", "this program"], ["model", "Model", "the AI"], ["you", "You", "it waits for you"]].map(([id, who, what]) =>
  h("div", {}, h("span", { class: `pz-who w-${id}` }, who), h("span", { class: "muted" }, " " + what))));

export function drawList(box) {
  const old = box.querySelector(".pz-cards")?.scrollTop || 0;
  const own = S.facts.mine.filter((c) => c.own || !c.pack), packs = Map.groupBy ? [...Map.groupBy(S.facts.mine.filter((c) => !c.own && c.pack), (c) => c.pack)] : [];
  box.replaceChildren(h("div", { class: "pz-cards", tabindex: "-1" }, h("p", { class: "muted small pz-hint" }, "Click a card to see what really happens in it."), legend(),
    ...S.facts.big.flatMap((g) => [h("h2", {}, g.title), ...g.cards.map(card)]),
    h("h2", {}, "Your tools and workflows"), ...own.sort((a, b) => (b.kind === "workflow") - (a.kind === "workflow")).map(card),
    ...packs.map(([name, cards]) => h("details", { class: "pz-pack", open: S.packs.has(name) || null, ontoggle: (e) => { if (e.target.open) S.packs.add(name); else S.packs.delete(name); } }, h("summary", {}, `${name} `, h("span", { class: "muted small" }, `${cards.length} tools, imported`)), cards.map(card))),
    h("p", { class: "muted small" }, own.length || packs.length ? "" : "None yet. A workflow you save shows up here. ", "For a new tool, type in the chat: ", h("i", {}, "Make a tool for yourself that turns sound files into mp3"), "."),
    h("button", { type: "button", class: "pz-link small", "data-k": "newtool", onclick: newTool }, "Make a tool by hand (technical)")));
  box.querySelector(".pz-cards").scrollTop = old;
}

function card(c) {
  const seen = S.openCard === c.name, id = "card:" + c.name;
  return h("div", { class: `pz-card${seen ? " open" : ""}`, "data-card": c.name },
    h("button", { type: "button", class: "pz-head", "data-k": id, "aria-expanded": String(seen), onclick: () => { S.openCard = seen ? "" : c.name; draw(); document.querySelector(`[data-card="${CSS.escape(c.name)}"]`)?.scrollIntoView({ block: "nearest" }); } },
      tab(c.icon), h("span", { class: "pz-title" }, h("b", {}, c.title), c.kind ? h("span", { class: "pz-mark" }, c.kind) : "", c.kind === "tool" && c.runs ? h("code", { class: "pz-runs" }, c.runs) : c.short ? h("span", { class: "pz-short" }, c.short) : ""), h("span", { class: "pz-arrow", "aria-hidden": "true" }, seen ? "▴" : "▾")),
    h("button", { type: "button", class: "btn small pz-plus", "data-k": "add:" + c.name, title: "Add it to the workflow", "aria-label": `Add ${c.title}`, disabled: !!S.edit, onclick: () => add(c.name) }, "Add"),
    seen ? h("div", { class: "pz-body" }, c.when === c.short ? "" : h("p", {}, c.when), h("b", { class: "small" }, "What happens"), insides(c.lines), h("p", { class: "small" }, h("b", {}, "You get: "), c.gives + "."),
      c.kind || c.name.startsWith("loop:") || ["ask_me", "change_the_app"].includes(c.name) ? "" : h("p", { class: "muted small" }, "The exact steps follow your words. In the workflow you see them for yours."),
      c.own ? h("div", { class: "row" }, c.kind === "workflow" ? h("button", { type: "button", class: "btn small", "data-k": "open:" + c.name, onclick: () => open(c.name) }, "Open it") : h("button", { type: "button", class: "pz-link small", "data-k": "edit:" + c.name, onclick: () => openTool(c.name) }, "Edit the details (technical)"),
        h("button", { type: "button", class: "link small", onclick: () => drop(c.name) }, "Delete")) : "") : "");
}
