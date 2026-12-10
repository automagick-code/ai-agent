// Left-side model list. Exports drawList(el, opts).
import { $, h } from "./api.js";
import { playButton } from "./playbtn.js";

const STAR_ON = "★";
const STAR_OFF = "☆";

export function drawList(el, { models, selected, starred, serverKey, serverState, onSelect, onPlay, onStop }) {
  el.replaceChildren(
    h("button", { type: "button", class: "ms-pill" + (selected === "" ? " selected" : ""),
      onclick: () => onSelect("") }, "Default template"),
    h("div", { class: "ms-section-label" }, "Models"),
    ...models.map((c) => {
      const running = serverKey === c.key && (serverState === "starting" || serverState === "ready");
      const starBtn = h("button", { type: "button", class: "ms-star", title: starred.has(c.key) ? "Unstar" : "Star",
        onclick: (e) => { e.stopPropagation(); onStar(c.key); } }, starred.has(c.key) ? STAR_ON : STAR_OFF);
      const pbtn = playButton({ state: running ? serverState : "idle", disabled: !running,
        onPlay: () => onPlay(c.key), onStop: () => onStop(c.key) });
      const row = h("button", { type: "button", class: "ms-pill" + (selected === c.key ? " selected" : ""),
        onclick: () => onSelect(c.key) }, starBtn, `${c.model} · ${c.quant}`, pbtn);
      return row;
    })
  );
}
