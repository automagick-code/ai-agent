// How full the model's memory is with this chat: "16k/100k" under the chats. The plan knows it best (it counts what is really sent), else the last reply says it.
const short = (n) => (n >= 1e3 ? Math.round(n / 1e3) + "k" : String(n));
let reply = { used: null, ctx: 0 }, plan = null;

export function set(used, ctx) { reply = { used, ctx: Number(ctx) || 0 }; }
/** The chat on the screen, from its plan: { tokens, window }. null = it has none. */
export function chat(room) { plan = room?.tokens != null ? room : null; }

export function line(make) {
  const used = plan ? plan.tokens : reply.used, ctx = plan ? plan.window : reply.ctx, part = used != null && ctx ? used / ctx : 0;
  return make("", `${used == null ? "–" : short(used)}/${ctx ? short(ctx) : "–"}`, used == null ? "The model's memory: nothing sent yet in this chat" : `The model's memory: this chat fills ${Math.round(part * 100)}% (${used.toLocaleString()} of ${ctx.toLocaleString()} tokens)`, "room" + (part >= 0.7 ? " full" : ""));
}
