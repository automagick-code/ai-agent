// Left-side model list. Exports drawList(el, opts).
import { $, h } from "./api.js";
import { playButton } from "./playbtn.js";

const STAR_ON = "★";
const STAR_OFF = "☆";

export function drawList(el, { models, selected, starred, serverKey, serverState, onSelect, onPlay, onStop, onStar }) {
  el.replaceChildren(
    ...models.map((c) => {
      const running = serverKey === c.key && (serverState === "starting" || serverState === "ready");
      const starBtn = h("button", { type: "button", class: "ms-star" + (starred === c.key ? " on" : ""), title: starred === c.key ? "Unstar" : "Star",
        onclick: (e) => { e.stopPropagation(); onStar(c.key); } }, starred === c.key ? STAR_ON : STAR_OFF);
      const pbtn = playButton({ state: running ? serverState : "idle",
        onPlay: () => onPlay(c.key), onStop: () => onStop(c.key) });
      const name = h("span", { class: "ms-name-text", style: "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1" }, `${c.model.name}:${c.quant.quant}`);
      const row = h("button", { type: "button", class: "ms-pill" + (selected === c.key ? " selected" : ""),
        onclick: () => onSelect(c.key) }, name, starBtn, pbtn);
      return row;
    })
  );
}
