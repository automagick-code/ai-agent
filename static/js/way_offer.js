// Under an answer: it went well on a website, and no way to do it is kept there yet (core/keep_way.py after; setting browser.keep_way).
import { api, h } from "./api.js";

/** w: {site, key, kept, said}. What he answered stays with the chat. */
export function wayRow(w) {
  const row = h("div", { class: "row wrap small pytest-offer" }), says = (text) => row.replaceChildren(h("span", { class: "muted", role: "status" }, text));
  if (w.kept) w.said = `How it was done on ${w.site} is kept for the next time (job flow "${w.kept}").`;
  if (w.said) { says(w.said); return row; }
  const button = (label, body, more = "") => h("button", { type: "button", class: "btn small" + more, onclick: async () => { try { w.said = (await api("/api/diary", body)).said; } catch (e) { w.said = e.message; } says(w.said); } }, label);
  row.append(h("span", { class: "muted" }, `This worked on ${w.site}. Do it the same way there next time?`), button("Yes, keep it", { keep: w.key, name: `On ${w.site}`.slice(0, 56), site: w.site }, " primary"), button("No", { no_way: w.site }));
  return row;
}
