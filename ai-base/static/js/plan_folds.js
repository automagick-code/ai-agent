// Which steps he folded by hand, for each chat, kept in this browser. All others show what is under them.
const KEY = "plan-folds", CHATS = 60;          // so many chats are remembered, the oldest go first
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
let all = null;

export const folded = (chat, id) => ((all ??= read())[chat] || []).includes(id);

export function fold(chat, id, shut) {
  all = read();                                // another window may have changed it
  const ids = (all[chat] || []).filter((x) => x !== id);
  delete all[chat];                            // to the end: used last
  if (shut) ids.push(id);
  if (ids.length) all[chat] = ids;
  for (const old of Object.keys(all).slice(0, -CHATS)) delete all[old];
  try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* not remembered */ }
}
