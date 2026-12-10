// Left-side model list. Exports drawList(el, opts).
import { $, h } from "./api.js";
import { playButton } from "./playbtn.js";

const STAR_ON = "★";
const STAR_OFF = "☆";

export function drawList(el, { models, selected, starred, serverKey, serverState, onSelect, onPlay, onStop, onStar }) {
  el.replaceChildren(
    ...models.flatMap((c) => {
      const running = serverKey === c.key && (serverState === "starting" || serverState === "ready");
      const starBtn = h("button", { type: "button", class: "ms-star" + (starred === c.key ? " on" : ""), title: starred === c.key ? "Unstar" : "Star",
        onclick: (e) => { e.stopPropagation(); onStar(c.key); } }, starred === c.key ? STAR_ON : STAR_OFF);
      const pbtn = playButton({ state: running ? serverState : "idle",
        onPlay: () => onPlay(c.key), onStop: () => onStop(c.key) });
      const name = h("span", { class: "ms-name-text", style: "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1" }, `${c.model.name}:${c.quant.quant}`);
      const row = h("button", { type: "button", class: "ms-pill" + (selected === c.key ? " selected" : ""),
        onclick: () => onSelect(c.key) }, name, starBtn, pbtn);
      const parts = [row];
      if (selected === c.key) {
        const i = c.model.info || {};
        const q = c.quant;
        const metaLines = [];
        // line 1
        const l1 = ["arch", i.architecture]
          .concat(i.moe ? ["MoE"] : [])
          .concat(c.vision ? ["vision"] : []);
        metaLines.push(l1.join(" · "));
        // line 2
        const l2 = [`${q.size_gb} GB`, `${i.block_count || q.block_count} layers`];
        if (i.experts) l2.push(`${i.experts} experts`);
        metaLines.push(l2.join(" · "));
        // line 3
        if (i.context_length) metaLines.push(`max context ${i.context_length}`);
        const meta = h("div", { class: "ms-meta" }, metaLines.map((t) => h("span", {}, t)));
        parts.push(meta);
      }
      return parts;
    })
  );
}
