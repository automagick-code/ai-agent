// Context ring in the right panel: fills as the context gets full. "2.1k / 80.0k", like Unsloth.
import { $ } from "./api.js";

const short = (n) => (n == null || n === "" ? "–" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n));
let last = "";

export function set(used, ctx) {
  ctx = Number(ctx) || 0;
  const key = used + "/" + ctx;
  if (key === last) return;
  last = key;
  const part = used != null && ctx ? Math.min(used / ctx, 1) : 0;
  const r = 7, round = 2 * Math.PI * r;
  const color = part >= 0.9 ? "var(--err)" : part >= 0.7 ? "var(--warn)" : "var(--accent)";
  $("ctxMeter").innerHTML =
    `<svg viewBox="0 0 18 18" width="16" height="16" aria-hidden="true">` +
    `<circle cx="9" cy="9" r="${r}" fill="none" stroke="var(--line-hi, #3a4150)" stroke-width="2.5"/>` +
    `<circle cx="9" cy="9" r="${r}" fill="none" stroke="${color}" stroke-width="2.5" stroke-linecap="round" ` +
    `stroke-dasharray="${(part * round).toFixed(2)} ${round.toFixed(2)}" transform="rotate(-90 9 9)"/></svg>` +
    `<span>${short(used)} / ${short(ctx || null)}</span>`;
  $("ctxMeter").title = used != null && ctx
    ? `Context: ${used.toLocaleString()} of ${ctx.toLocaleString()} tokens (${Math.round(part * 100)}% full)`
    : "Context: nothing sent yet in this chat";
}
