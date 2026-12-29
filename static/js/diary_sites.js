// Page Computer use, Browser: how many websites it went to, and each visit to a website: when, how long, what it did there (core/diary_sites.py). The words come from the app's own log.
import { api, h } from "./api.js";
import { chatLink } from "./activity.js";
import { bits, pageLink, day, keep } from "./diary.js";

let all = null, asked = false, more = new Set();
const of = {}, FIRST = 8;
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const forgetVisits = () => { all = null; asked = false; more = new Set(); for (const k of Object.keys(of)) delete of[k]; };

/** "This week: 23 websites, 1 hour 40 minutes." redraw: the names below then show their visits too. */
export function week(redraw) {
  if (!asked) { asked = true; api("/api/diary?sites=1").then((d) => { all = d; redraw(); }).catch(() => {}); }
  const w = all?.week;
  if (!w) return "";
  const read = w.read ? `${w.sites ? " It also read" : "It read"} pages of ${w.read} website${w.read > 1 ? "s" : ""} without your browser.` : "";
  return h("p", { class: "small" }, h("b", {}, "This week: "), w.sites ? `${w.sites} website${w.sites > 1 ? "s" : ""}, ${w.long}.` : "it was on no website in your browser.", read ? ` ${read.trim()}` : "");
}

/** For the grey line under a website's name. */
export const visited = (name) => { const s = all?.sites[name]; return s ? `${s.n} visit${s.n > 1 ? "s" : ""}, ${s.long} in all` : ""; };

/** The visits to one website, the newest first. bare: what stands there when the log has none (it was switched off). */
export function visits(name, bare) {
  const box = h("div", {});
  const put = () => {
    const d = of[name];
    if (!d.visits.length && !d.bare) return box.replaceChildren(...bare);
    const list = more.has(name) ? d.visits : d.visits.slice(0, FIRST);
    box.replaceChildren(h("div", { class: "perm-row" }, h("div", { class: "perm-text diary-visits" }, h("b", {}, "What it did there"), list.map((v) => h("div", { class: "diary-part" }, h("b", {}, `${day(v.at)}, ${clock(v.at)}`), h("span", { class: "muted" }, `, ${v.long}`), ": ", bits(v.bits), ". ", pageLink(v.url),
      h("div", { class: "muted small" }, `${v.who === "timer" ? "Timed job: " : "For: "}\u201c${v.fors[0]}\u201d${v.fors.length > 1 ? " and more" : ""} `, chatLink(v.chat), v.key ? h("button", { type: "button", class: "link small", onclick: (e) => { const at = e.target; keep(v.key, name, `On ${name.replace(/\.\w+$/, "")}`, (t) => at.replaceWith(h("span", {}, t))); } }, "Keep this as the way to do it here") : ""))),
    list.length < d.visits.length ? h("button", { type: "button", class: "link small", onclick: () => { more.add(name); put(); } }, `Show ${d.visits.length - list.length} more`) : d.more ? h("div", { class: "muted small" }, d.visits.length ? `And ${d.more} older visit${d.more > 1 ? "s" : ""}: only the numbers of them are kept.` : `${d.more} visit${d.more > 1 ? "s" : ""}, older than the log: only the numbers are kept.`) : "")));
  };
  if (of[name]) put();
  else api(`/api/diary?site=${encodeURIComponent(name)}`).then((d) => { of[name] = d; put(); }).catch(() => box.replaceChildren(...bare));
  return [box];
}
