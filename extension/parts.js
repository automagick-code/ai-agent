// THE PARTS OF A PAGE: "this is a thread, this is its price". One thing he (or the model) points at is enough to find all that are built the same way, on this page and on others of the website (core/site_parts.py keeps them).
// Runs inside the page, after page.js, in the same world that the page's scripts can not reach.
(() => {
const own = globalThis.__own;
if (!own || own.pattern) return true;
const t = own.tools, flat = (x, n) => String(x || "").replace(/\s+/g, " ").trim().slice(0, n);
/** Names of classes that say something: none with a number in it (they count, or are made anew with each version of the website). */
const classes = (el) => [...el.classList].filter((c) => /^[a-z][a-z_-]{1,40}$/i.test(c) && !/^(?:active|selected|hover|focus|open|first|last|odd|even|visited|read|unread|new|sticky)$/i.test(c));
const quote = (c) => `.${CSS.escape(c)}`;
/** One step of the way to it: what it is, and the class names it shares with most of its neighbors. */
function step(el) {
  const like = el.parentNode ? [...el.parentNode.children].filter((x) => x.localName === el.localName) : [el];
  const names = classes(el).filter((c) => like.length < 3 || like.filter((x) => x.classList.contains(c)).length >= like.length / 2).slice(0, 4);
  const role = el.getAttribute("role"), test = el.getAttribute("data-testid");
  return el.localName + names.map(quote).join("") + (role && !names.length ? `[role=${JSON.stringify(role)}]` : "") + (test && !/\d/.test(test) && !names.length ? `[data-testid=${JSON.stringify(test)}]` : "");
}
const way = (el) => { const out = []; for (let x = el; x && x !== document.body && x !== document.documentElement && out.length < 5; x = x.parentElement) out.unshift(step(x)); return out; };
const roots = () => { const out = [document], all = [document]; while (all.length && out.length < 300) for (const el of all.pop().querySelectorAll("*")) if (el.shadowRoot && out.length < 300) { out.push(el.shadowRoot); all.push(el.shadowRoot); } return out; };
/** All that fit this way. On another page the outer steps may differ: then fewer of them count, as long as something still tells it apart. */
function fits(steps, where) {
  for (let i = 0; i < steps.length; i++) {
    const rest = steps.slice(i);
    if (i && !/[.[]/.test(rest.join("")) ) break;
    if (i && !/[.[]/.test(rest[rest.length - 1]) && rest.length < 2) break;
    const got = []; for (const r of where) try { got.push(...r.querySelectorAll(rest.join(" > "))); } catch { return []; }
    const shown = got.filter((el) => t.seen(el) && el.getBoundingClientRect().width > 2); if (shown.length) return shown.slice(0, 400);
  }
  return [];
}
own.alike = (el) => fits(way(el), roots());
own.pattern = (n) => { const el = typeof n === "number" ? t.els[n - 1] : n; return el?.isConnected ? { way: way(el), count: own.alike(el).length, example: flat(t.words(el), 160) } : null; };
const number = (el) => { const it = t.els.indexOf(el) >= 0 ? el : t.els.find((x) => el.contains(x)) || t.els.find((x) => x.contains(el)); return it ? t.els.indexOf(it) + 1 : 0; };
/** What is known of this website, found on this page: each part with what stands in it. parts: [{name, way}] */
own.known = (parts) => {
  const where = roots(), rows = parts.map((p) => ({ name: p.name, els: fits(p.way, where) })).filter((r) => r.els.length);
  // a part that mostly stands inside another one belongs to it: the price to its thread. Of several the closest counts
  for (const r of rows) {
    const over = rows.filter((o) => o !== r && o.els.length > 1 && r.els.filter((e) => o.els.some((x) => x !== e && x.contains(e))).length > r.els.length / 2);
    r.up = over.find((o) => !over.some((p) => p !== o && o.els[0].contains(p.els[0]))) || null;
  }
  return rows.filter((r) => !r.up).map((r) => ({ name: r.name, count: r.els.length, items: r.els.slice(0, 60).map((el) => ({ n: number(el), text: flat(t.words(el), 200),
    has: rows.filter((c) => c.up === r || c.up?.up === r).flatMap((c) => c.els.filter((x) => el.contains(x)).slice(0, 3).map((x) => [c.name, number(x), flat(x.localName === "img" ? x.alt || "a picture" : t.words(x), 200)])) })) }));
};
/** What repeats on the page and is not known yet, the biggest first, and buttons nobody gave a name. One of each gets a number. */
own.unknown = (parts) => {
  const where = roots(), had = new Set(parts.flatMap((p) => fits(p.way, where))), groups = [];
  const inKnown = (el) => { for (let x = el; x; x = x.parentElement) if (had.has(x)) return true; return false; };
  for (const r of where) for (const box of r.querySelectorAll("*")) {
    if (box.children.length < 3) continue;
    const kinds = new Map(); for (const c of box.children) { const k = step(c); kinds.set(k, [...(kinds.get(k) || []), c]); }
    for (const list of kinds.values()) {
      const shown = list.filter(t.seen); if (shown.length < 3 || ["option", "br", "path", "script"].includes(shown[0].localName)) continue;
      const q = shown[0].getBoundingClientRect(), text = flat(t.words(shown[0]), 160); if (q.width * q.height < 1500 || !text || inKnown(shown[0])) continue;
      groups.push({ el: shown[0], count: shown.length, text, size: q.width * q.height * Math.min(shown.length, 30) });
    }
  }
  groups.sort((a, b) => b.size - a.size);
  const out = []; for (const g of groups) if (out.length < 6 && !out.some((o) => o.el.contains(g.el) || g.el.contains(o.el))) out.push(g);
  const put = (el) => { const i = t.els.indexOf(el); return i < 0 ? t.els.push(el) : i + 1; };
  const bare = t.els.filter((el) => el.isConnected && t.seen(el) && ["button", "link"].includes(t.kind(el)) && !/\p{L}/u.test(t.name(el)) && !inKnown(el)).slice(0, 5);
  return { groups: out.map((g) => [put(g.el), g.count, g.text]), bare: bare.map((el) => [put(el), t.code(el)]) };
};
return true;
})();
