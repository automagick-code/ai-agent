// The small message "news.com closed: 12 cookies deleted" (his question 12-30: "how do I know when it's deleting cookies?"; core/site_mine.py). It comes with the answer the page asks for every 15 seconds anyway (activity.js),
// takes no focus and goes away by itself. Is this window not to be seen, nothing comes up, also not later: it stands under Computer use, Browser.
import { api, h } from "./api.js";
import { show } from "./nav.js";
import { showGone } from "./tools_browser.js";

const STAYS = 12000;
let last = Date.now() / 1000, rows = [], box = null, timer = 0;
document.addEventListener("visibilitychange", () => { last = Date.now() / 1000; });
const many = (n) => `${n} cookie${n === 1 ? "" : "s"}`, sum = (how) => rows.filter((r) => r[3] === how).reduce((n, r) => n + r[2], 0);

/** gone: [[when, website, cookies, "clean" or "show"]], what went in the last minute, the oldest first. */
export function news(gone) {
  const fresh = gone.filter((r) => r[0] > last);
  if (!fresh.length) return;
  last = fresh.at(-1)[0];
  if (document.hidden) return;
  rows = [...(box?.isConnected ? rows : []), ...fresh];      // one is still there: they go together
  draw();
}

function draw(said = "") {
  const sites = [...new Set(rows.map((r) => r[1]))], went = sum("clean"), would = sum("show");
  const button = (label, onclick) => h("button", { type: "button", class: "btn small", onclick }, label);
  const what = [went ? `${many(went)} deleted` : "", would ? `${went ? would : many(would)} would go` : ""].filter(Boolean).join(", ");
  box ||= h("div", { class: "gone-note", role: "status", onpointerenter: () => clearTimeout(timer), onpointerleave: () => later(4000) });
  box.replaceChildren(h("div", {}, said || `${sites.length === 1 ? sites[0] : `${sites.length} websites`} closed: ${what}`), said ? "" : h("div", { class: "row" },
    sites.length === 1 ? button("Keep them next time", () => keep(sites[0])) : button("See them", () => { shut(); showGone(); show("Computer use", "Browser"); }), button("Close", shut)));
  if (!box.isConnected) document.body.append(box);
  later(said ? 4000 : STAYS);
}
const later = (ms) => { clearTimeout(timer); timer = setTimeout(shut, ms); };
function shut() { clearTimeout(timer); box?.remove(); rows = []; }

async function keep(name) {
  try { await api("/api/browser", { own: { name, put: { mine: "keep" } } }); draw(`Cookies of ${name} stay from now on.`); } catch (e) { draw(e.message); }
}
