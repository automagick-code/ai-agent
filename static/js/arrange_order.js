// ARRANGE, part 2: his order as plain lists, without the page: what "Move up", "Put inside" and so on do to it. Tried in tests/test_arrange.py.
// model = [{name, groups: [[names]]}]: the headings of a page with their boxes. kids = {row: the row it lies inside}.
// Kept as rows: { heading: ["|", a, b, "|", c] }, "|" = a new box. A list without it is from before 0.77 and only sorts inside of the boxes.
export const find = (model, name) => { for (const [s, sec] of model.entries()) for (const [g, group] of sec.groups.entries()) { const n = group.indexOf(name); if (n >= 0) return { s, g, n, group, sec }; } return null; };
/** A row with what lies inside of it. */
export const family = (group, n, kids) => { const out = [group[n]]; for (let k = n + 1; k < group.length && kids[group[k]] === group[n]; k++) out.push(group[k]); return out; };
const tidy = (model) => { for (const s of model) s.groups = s.groups.filter((g) => g.length); };
export function take(model, name, kids) { const at = find(model, name), list = family(at.group, at.n, kids); at.group.splice(at.n, list.length); return list; }

/** One place up or down; over the edge into the next box, and into the next heading. whole(name): a box of its own. false = there is no further. */
export function step(model, name, by, kids, whole) {
  const { s, g, n, group, sec } = find(model, name), list = family(group, n, kids), alone = list.length === group.length;
  const near = by < 0 ? group[n - 1] : group[n + list.length];
  if (kids[name]) { if (!near || kids[near] !== kids[name]) return false; group.splice(n, 1); group.splice(n + by, 0, name); return true; }
  if (near !== undefined) {
    let to = by < 0 ? n - 1 : n + list.length;
    if (by < 0) while (kids[group[to]] && to) to--; else to += family(group, to, kids).length;
    group.splice(n, list.length); group.splice(by < 0 ? to : to - list.length, 0, ...list);
    return true;
  }
  const other = sec.groups[g + by];
  if (other && (whole(name) || whole(other[0]) && alone)) [sec.groups[g], sec.groups[g + by]] = [other, group];
  else {
    const next = other ? null : model[s + by];
    if (!other && !next) return false;
    group.splice(n, list.length);
    const edge = other || (by < 0 ? next.groups.at(-1) : next.groups[0]);
    if (edge && !whole(edge[0]) && !whole(name)) by < 0 ? edge.push(...list) : edge.unshift(...list);
    else { const into = next || sec, at = next ? (by < 0 ? into.groups.length : 0) : by < 0 ? g : g + 1; into.groups.splice(at, 0, list); }
  }
  tidy(model);
  return true;
}
/** Beside another thing: where it is dropped. */
export function beside(model, name, other, below, kids, whole) {
  if (name === other || kids[other] === name) return false;
  const list = take(model, name, kids), host = kids[other] && !below ? kids[other] : other, at = find(model, host);
  if (whole(name) || whole(host)) {
    const rest = below ? at.group.splice(at.n + family(at.group, at.n, kids).length) : at.group.splice(at.n);
    at.sec.groups.splice(at.g + 1, 0, list, rest);
  } else at.group.splice(below ? at.n + family(at.group, at.n, kids).length : at.n, 0, ...list);
  tidy(model);
  return true;
}
/** Under a heading, at its end (or on top). */
export function under(model, name, head, kids, whole, top = false) {
  const list = take(model, name, kids), sec = model.find((x) => x.name === head), boxes = sec.groups.filter((g) => !whole(g[0]) && g.length), box = top ? boxes[0] : boxes.at(-1);
  if (whole(name) || !box) top ? sec.groups.unshift(list) : sec.groups.push(list); else top ? box.unshift(...list) : box.push(...list);
  tidy(model);
}
/** The row above it that can take it in, or "". */
export function above(model, name, kids, whole) {
  const { group, n } = find(model, name);
  if (whole(name) || kids[name] || family(group, n, kids).length > 1) return "";
  for (let k = n - 1; k >= 0; k--) if (!kids[group[k]]) return group[k];
  return "";
}
export function out(model, name, kids) { const at = find(model, name), host = kids[name]; at.group.splice(at.n, 1); delete kids[name]; const h = at.group.indexOf(host); at.group.splice(h < 0 ? at.n : h + family(at.group, h, kids).length, 0, name); }

/** For the settings file. What is not on the page just now (a row that only shows at times) keeps its place behind the one it stood behind. */
export function write(p, model) {
  const here = new Set(model.flatMap((s) => s.groups.flat())), old = p.rows || {};
  p.order = [...model.map((s) => s.name).filter(Boolean), ...(p.order || []).filter((n) => !model.some((s) => s.name === n))];
  p.rows = Object.fromEntries([...Object.entries(old).filter(([k]) => !model.some((s) => s.name === k)).map(([k, v]) => [k, v.filter((x) => !here.has(x))]), ...model.map((s) => {
    const list = s.groups.flatMap((g) => ["|", ...g]);
    (old[s.name] || []).forEach((x, n, all) => { if (x === "|" || here.has(x) || list.includes(x)) return; let k = n - 1; while (k >= 0 && (all[k] === "|" || !list.includes(all[k]))) k--; list.splice(k >= 0 ? list.indexOf(all[k]) + 1 : Math.min(1, list.length), 0, x); });
    return [s.name, list];
  })]);
}
/** The boxes of a kept list. now: [[names]] as the app has them, for the lists of before. */
export function read(list, now) {
  if (list[0] === "|") return list.reduce((out, x) => { x === "|" ? out.push([]) : out.at(-1).push(x); return out; }, []).filter((g) => g.length);
  const out = now.map((g) => list.filter((x) => g.includes(x))), more = list.filter((x) => !now.flat().includes(x));
  (out[0] ||= []).push(...more);
  return out.filter((g) => g.length);
}
/** What he never moved keeps its place, the others take the places that are theirs in his order. */
export function sorted(list, name, order) {
  const mine = list.filter((x) => order.includes(name(x))).sort((a, b) => order.indexOf(name(a)) - order.indexOf(name(b)));
  return list.map((x) => (order.includes(name(x)) ? mine.shift() : x));
}
