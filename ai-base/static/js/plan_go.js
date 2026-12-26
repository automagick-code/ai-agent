// Will a step go or not, and why, in his words: the color of its text in the plan (green / red) and the hover text. Only thinking, it draws nothing.
const LEFT = ["waiting", "open"];
/** One goal only: it says the same as his wish, so it is left out, and the numbers get shorter. */
export const single = (plan) => { const top = plan.items.filter((i) => i.parent === null); return top.length === 1 && top[0].kind === "goal" ? top[0] : null; };
export const number = (plan, i) => (single(plan) ? i.number.split(".").slice(1).join(".") : i.number);

/** The step in a few words. */
export const title = (i) => (i.text || i.what).split(/(?<=[a-z0-9)"'])[.:;](?:\s|$)/i)[0];

/** Can the sign at its left be clicked for green / red: a step that has not begun, no heading, none of the app's small ones. After the end there is nothing to stop. */
export const switches = (plan, i) => i.stands === "waiting" && !i.now && !i.small && i.kind !== "goal" && i.kind !== "later" && !String(i.id).startsWith("new-") && (plan.open || i.hold);

/** The steps it stands under, the nearest first. */
export function above(plan, i) {
  const by = new Map(plan.items.map((x) => [x.id, x])), out = [];
  for (let up = by.get(i.parent); up; up = by.get(up.parent)) out.push(up);
  return out;
}

/** { go: true = green, false = red, null = no color (finished, or a heading that has its steps under it); why } */
export function goes(plan, i) {
  if (!LEFT.includes(i.stands)) return { go: null, why: "" };
  const till = (x) => (x.until ? `until ${x.until.says}. Then it goes on by itself.` : "");
  if (i.hold) return { go: false, why: i.until ? `Red: it stops here ${till(i)}` : "Red: it will not begin before you say so. Press \"Go on\" when it gets here, or click the step and choose \"Let it go\"." };
  const ups = above(plan, i), up = ups.find((x) => x.hold);
  if (up) return { go: false, why: `Red: it belongs to "${title(up)}", and that one is red${up.until ? ` ${till(up)}` : "."}` };
  const next = i.pending === "it goes here next" || String(i.id).startsWith("new-");
  if (!plan.open && !next && !plan.items.some((x) => x.pending === "it goes here next" || String(x.id).startsWith("new-")))
    return { go: false, why: "Red: the work has ended, so this will not be done. Click it and choose \"Go here now\" if you want it." };
  if (i.kind === "later") return { go: null, why: "Its steps are made when its turn comes." };
  if (i.kind === "goal") return { go: null, why: "" };
  if (i.now && !next) return { go: true, why: plan.running ? "Green: it is being worked on now." : "Green: the work stands here. Write \"go on\" and it continues." };
  const before = plan.items.slice(0, plan.items.indexOf(i)).find((x) => x.hold && LEFT.includes(x.stands) && !ups.includes(x));
  if (before && !next) return { go: true, why: `Green: it goes by itself, but the red step "${title(before)}" comes first and stops the work there.` };
  return { go: true, why: plan.running || next ? "Green: it goes by itself when its turn comes." : "Green: it goes by itself when its turn comes. The work is paused: write \"go on\"." };
}
