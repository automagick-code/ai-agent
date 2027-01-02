// ARRANGE, part 1: what a page of the settings is made of. It is read off the page itself: headings, and below each the boxes with their rows. A thing that can be moved is a ROW of a box, or a whole BOX that has a name of its own (a folded part, a kind of work).
// A heading may stand in the page or in a box inside of it; the boxes in between do not matter here.
const HEAD = "h1, .page-head", CARD = ".perm-card, .card-box", ROW = ".perm-row, .with-sub, .update-row", WHOLE = "details, .tests-kind, .look-row", OURS = ".info-wrap, .arr, .arr-fold, .tests-better";
export const root = () => document.querySelector(".view:not(.hidden) .page");

const plain = (el) => [...el.childNodes].filter((n) => n.nodeType === 3 || n.nodeType === 1 && !n.matches(OURS)).map((n) => n.textContent).join("").replace(/^[\s\u25b8\u25be]+/, "").replace(/\s+/g, " ").trim();
/** The words of a name as the app writes it, also when he calls it something else. */
const word = (el) => (el ? el.dataset.arrName || plain(el).replace(/\s*\([^)]*\d[^)]*\)\s*$/, "") : "");
const isHead = (el) => el.matches(HEAD);
const holds = (el) => !el.matches(CARD) && [...el.querySelectorAll(HEAD)].some((x) => !x.closest(`${CARD}, dialog`));

const left = (el) => before.has(el) && !el.matches(CARD) && blank(el);      // a box in between whose parts he moved away
/** The page as one row of parts: headings, and what stands between them. */
function leaves(el, out = []) {
  for (const c of el.children) if (!c.matches(".arr-add, dialog") && !left(c)) isHead(c) || !holds(c) ? out.push(c) : leaves(c, out);
  return out;
}
export const headLine = (head) => (head.matches("h1") ? head : head.querySelector("h1") || head);
/** [{name, head, els}]; what stands before the first heading has the name "" and no head. */
export function sections(page = root()) {
  const out = [{ name: "", head: null, els: [] }], times = {};
  const once = (n) => ((times[n] = (times[n] || 0) + 1) > 1 ? `${n} #${times[n]}` : n);      // two headings with the same words
  for (const el of page ? leaves(page) : []) if (isHead(el)) out.push({ name: once(word(headLine(el))), head: el, els: [el] }); else out.at(-1).els.push(el);
  return out.filter((s) => s.head || !s.els.every(blank));
}

/** Where the name of a row or box stands. */
export const nameSpot = (el, whole) => (whole ? el.querySelector(el.matches("details, .tests-kind") ? "summary" : ".look-name, h2, b") : el.querySelector(".tool-name, .perm-text > b, .tests-model > b"));
export const rowLine = (el) => (el.matches(".perm-row, .update-row") ? el : el.matches(".with-sub") ? el.firstElementChild : el.querySelector(".perm-row") || el);
/** The rows of a box. One that lies alone in a box of its own (a connection with its form) moves with that. */
export function rows(card) {
  if (card.matches(WHOLE)) return [];
  return [...card.children].flatMap((c) => {
    if (c.matches(ROW)) return [c];
    if (c.matches("details, table") || isHead(c)) return [];
    const in_ = [...c.children].filter((x) => x.matches(ROW));
    return in_.length > 1 ? in_ : in_.length && c.firstElementChild === in_[0] ? [c] : [];
  }).filter((r) => word(nameSpot(r)));
}
export const rowName = (el) => word(nameSpot(el));
const boxes = new WeakSet();                           // those that had rows once: they stay boxes of rows, also when all rows are gone
const filled = (card) => { const yes = rows(card).length > 0; if (yes) boxes.add(card); return yes || boxes.has(card) || card.matches(".own-card, .arr-card"); };
/** The boxes of a heading, in order: {card, whole: its name, or "" when it is a box of rows}. */
export const cells = (s) => s.els.flatMap((el) => (el === s.head ? [] : el.matches(CARD) ? [el] : [...el.querySelectorAll(CARD)].filter((c) => !c.parentElement.closest(CARD)))).map((card) => ({ card, whole: filled(card) ? "" : word(nameSpot(card, true)) }));
/** All that can be moved under a heading: [{name, el, card, whole}]. */
export const items = (s) => cells(s).flatMap(({ card, whole }) => (whole ? [{ name: whole, el: card, card, whole: true }] : rows(card).map((el) => ({ name: rowName(el), el, card, whole: false }))));
export const blank = (el) => !el.querySelector("input, button, select, textarea, canvas, img, svg, iframe") && !plain(el);

// ---------- moving, and the way back ----------
const before = new Map(), from = new Map();            // a box -> its parts as the app had them; a moved part -> {box, next to it, its heading's other parts}
export function put(el, parent, next = null, group = null) {
  if (el === next || el.parentElement === parent && el.nextSibling === next) return;
  for (const p of [el.parentElement, parent]) if (p && !before.has(p)) before.set(p, [...p.childNodes]);
  if (!from.has(el) && el.parentElement) from.set(el, { box: el.parentElement, next: el.nextSibling, group });
  parent.insertBefore(el, next);
  if (from.get(el)?.box === parent) from.delete(el);
}
const same = (a, b) => (isHead(a) ? isHead(b) && word(headLine(a)) === word(headLine(b)) : Boolean(rowName(a)) && b.matches?.(`${ROW}, div, label`) && rowName(a) === rowName(b) || a.matches(CARD) && b.matches(CARD) && word(nameSpot(a, true)) && word(nameSpot(a, true)) === word(nameSpot(b, true)));
/** Parts of a page draw themselves anew. What was moved out of such a part is old then, and what was moved into it would be gone. */
export function settle() {
  for (const [el, was] of [...from]) {
    if (!from.has(el)) continue;
    const drop = (x) => { x.remove(); from.delete(x); };
    if (!was.box.isConnected) drop(el);
    else if ([...was.box.children].some((c) => c !== el && same(el, c))) for (const x of was.group || [el]) drop(x);
    else if (!el.isConnected) { was.box.insertBefore(el, was.next?.parentNode === was.box ? was.next : null); from.delete(el); }
  }
  for (const [box, parts] of before) { const all = parts.filter((n) => n.nodeType === 1 && !n.matches(".arr-add, .arr-grip")); if (!box.isConnected || all.filter((n) => n.parentNode).length * 2 < all.length) before.delete(box); }
}
/** Everything back to where the app had it. */
export function home() {
  for (const el of document.querySelectorAll(".own-head, .own-card, .arr-card")) { for (const c of [...el.children]) if (from.has(c)) from.get(c).box.append(c); el.remove(); }
  for (const [el, was] of from) if (was.box.isConnected && !el.isConnected) was.box.append(el);
  for (const [box, parts] of before) if (box.isConnected) { const live = parts.filter((n) => n.parentNode && (n.parentNode === box || from.get(n)?.box === box)); if (live.length) { const first = live[0].parentNode === box ? [...box.childNodes].findIndex((n) => live.includes(n)) : 0, mark = document.createComment(""); box.insertBefore(mark, box.childNodes[Math.max(0, first)] || null); mark.after(...live); mark.remove(); } }
  before.clear(); from.clear();
  for (const el of document.querySelectorAll("[data-arr-name]")) { say(el, el.dataset.arrShown, el.dataset.arrName); delete el.dataset.arrName; delete el.dataset.arrShown; }
}
/** Another name on the page; the app goes on knowing it by its own. */
export function call(el, name) {
  if (!el || el.dataset.arrShown === name) return;
  const own = word(el);
  if (say(el, el.dataset.arrShown || own, name)) { el.dataset.arrName = own; el.dataset.arrShown = name; }
}
function say(el, old, now) { const n = [...el.childNodes].find((x) => x.nodeType === 3 && x.textContent.includes(old)) || [...el.querySelectorAll("*")].flatMap((x) => (x.closest(OURS) ? [] : [...x.childNodes])).find((x) => x.nodeType === 3 && x.textContent.includes(old)); if (n) n.textContent = n.textContent.replace(old, () => now); return Boolean(n); }
