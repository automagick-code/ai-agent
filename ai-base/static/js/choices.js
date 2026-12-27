// A question at the end of an answer gets buttons: the choices it lists, or Yes and No. Plain code on the text, the model needs no tool for it. A click sends the choice as his message; he can always write something else.
import { h } from "./api.js";

const ITEM = /^\s*(?:[-*+]|\(?(?:\d{1,2}|[a-eA-E])[.)])\s+(.+)$/, BARE = (s) => s.replace(/[*_`]/g, "").trim();
const YES = /^(?:(?:ok(?:ay)?|so|and|now|then|also)[, ]+)?(?:shall|should|do you want|would you like|want me|may i|can i|is that|is this|are you|does that|do you|did you|ok(?:ay)? (?:to|if)|ready)\b/i;

/** [] or the texts for the buttons. */
export function choices(text) {
  const lines = String(text).replace(/```[\s\S]*?(?:```|$)/g, "").split("\n").filter((l) => l.trim()).slice(-14);
  const at = lines.findLastIndex((l) => BARE(l).endsWith("?"));
  if (at < 0) return [];
  const asks = BARE(lines[at]), below = lines.slice(at + 1), run = [];
  for (const l of below) { const m = l.match(ITEM); if (m) run.push(m[1]); else if (run.length && !/^\s{2,}/.test(l)) break; else if (!run.length) return []; }
  let list = run;
  if (!below.length) {                                   // the list stands above: "1. ... 2. ... Which one?"
    list = [];
    for (let i = at - 1; i >= 0; i--) { const m = lines[i].match(ITEM); if (m) list.unshift(m[1]); else if (list.length || !/^\s{2,}/.test(lines[i])) break; }
    if (!/\b(?:which|what|one|prefer|rather|either|or)\b/i.test(asks)) list = [];
  }
  list = list.map((x) => { const bold = x.match(/^\*\*(.+?)\*\*/); return BARE(bold ? bold[1] : x).replace(/\s+[\u2013\u2014-]\s.*$|:\s.*$/, "").replace(/[.:;,]$/, ""); });
  if (list.length >= 2 && list.length <= 5 && list.every((x) => x && x.length <= 90 && !x.endsWith("?"))) return list;
  const last = asks.split(/(?<=[.!?:])\s+/).at(-1);
  if (below.length || list.length) return [];
  return YES.test(last) && !/\bor\b/i.test(last) ? ["Yes", "No"] : [];
}

export function row(text, say) {
  const all = choices(text);
  return all.length ? h("div", { class: "row choices" }, all.map((c) => h("button", { type: "button", class: "btn small", onclick: () => say(c) }, c))) : "";
}
