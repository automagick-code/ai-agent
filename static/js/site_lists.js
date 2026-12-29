// Computer use, Browser: the lists of good and bad websites the app can fetch (core/site_lists.py). Nothing is fetched before the first click.
import { api, h } from "./api.js";
import { head, info, row, toggle } from "./opts.js";

let st = null, asked = false, timer = 0, fresh = { name: "", url: "", kind: "bad" };
const OWN = [["bad", "Bad websites: not opened"], ["ads", "Ads: not opened as a page"], ["good", "Good websites: well known"]];
const good = (r) => r.kind === "rank" || r.kind === "good";
let tried = { name: "", got: null };
const count = (n) => Number(n).toLocaleString("en-US"), size = (mb) => mb ? `${mb < 10 ? Math.round(mb * 10) / 10 : Math.round(mb)} MB` : "size not known";
const age = (at) => { const hours = Math.floor((st.time - at) / 3600); return hours < 1 ? "just now" : hours < 48 ? `${hours} hour${hours > 1 ? "s" : ""} ago` : `${Math.floor(hours / 24)} days ago`; };

/** redraw, tell: of the page; changed: the words beside his websites are other ones now. */
export function siteLists(redraw, tell, changed) {
  const take = (d) => { const done = st?.busy && !d.busy; st = d; redraw(); if (done) changed(); watch(); };
  const watch = () => { clearTimeout(timer); if (st.busy) timer = setTimeout(() => api("/api/site_lists").then(take).catch(() => { timer = setTimeout(watch, 3000); }), 900); };
  const send = async (body) => { try { take(await api("/api/site_lists", body)); if (!body.fetch) changed(); return true; } catch (e) { tell(e.message, true); return false; } };
  const button = (label, onclick, first, off) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), disabled: off, onclick }, label);
  const top = head("Lists of good and bad websites", "", "Free lists that others keep up. With them the app knows whether a website is well known or stands on a warning list for malware, phishing or fraud. A website on a warning list is not opened, not read, and left out of search results; what you set for a website yourself always counts more. "
    + "The lists are kept on this PC and looked up here: nobody learns which websites are visited. No list knows every bad website.");
  if (!st) { if (!asked) { asked = true; api("/api/site_lists").then(take).catch((e) => tell(e.message, true)).finally(() => { asked = false; }); } return [top, h("p", { class: "muted small" }, "Loading…")]; }
  const any = st.rows.some((r) => r.here), on = st.rows.filter((r) => r.on), all = on.reduce((n, r) => n + r.mb, 0);
  const state = (r) => st.busy && st.id === r.id ? `Fetching: ${(st.got / 1e6).toFixed(1)}${st.size ? ` of ${(st.size / 1e6).toFixed(1)}` : ""} MB` : r.here ? `${count(r.n)} websites, fetched ${age(r.at)}` : "Not fetched yet";
  const line = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), info(h("span", {}, `${r.about} Comes from ${r.from}, about ${size(r.mb)}, ${r.days > 1 ? "once a month" : "once a day"}.${r.license ? ` Terms: ${r.license}.` : ""} `, r.home ? h("a", { href: r.home, target: "_blank", rel: "noopener noreferrer" }, "Its page") : r.url)),
    h("div", { class: "small" }, h("span", { class: good(r) ? "site-good" : "site-bad" }, good(r) ? "\u2713 " : "\u2715 ", r.sort)), h("div", { class: "muted small" }, `${state(r)}, ${size(r.mb)}`), r.error ? h("div", { class: "small", style: "color:var(--err)" }, r.error) : ""),
    h("span", { class: "row" }, r.own ? button("Remove", () => send({ drop: r.id })) : "", any || r.own ? h("button", { type: "button", class: "act-ok", title: "Fetch it anew now", "aria-label": `Fetch ${r.name} anew now`, disabled: st.busy, onclick: () => send({ fetch: r.id }) }, "\u21bb") : "", toggle(r.on, (v) => send({ on: { id: r.id, on: v } }), `Use the list ${r.name}`)));
  const box = (key, label, place) => h("input", { value: fresh[key], "aria-label": label, placeholder: place, autocomplete: "off", oninput: (e) => { fresh[key] = e.target.value; } });
  return [top, h("div", { class: "perm-card" },
    any ? row("Keep them fresh by itself", "Warning lists once a day, the ranking once a month.", toggle(st.auto, (v) => send({ auto: v }), "Keep the lists fresh by itself"))
      : h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Not in use yet"), h("div", { class: "muted small" }, `Your click fetches the ${on.length} lists below, about ${size(all)} together, from the places named there. After that the app keeps them fresh by itself.`)), st.busy ? "" : button("Fetch the lists", () => send({ fetch: "all" }), true)),
    [...st.rows].sort((a, b) => good(b) - good(a)).map(line),
    any ? h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Try one"), info("Type a website and see what the app would do when the model wants to go there: your own list first, then the lists above."), tried.got ? h("div", { class: `small ${tried.got.good ? "site-good" : "site-bad"}`, role: "status" }, `${tried.got.good ? "\u2713" : "\u2715"} ${tried.got.name}: ${tried.got.say}.`) : ""),
      h("form", { class: "row", onsubmit: async (e) => { e.preventDefault(); if (!tried.name.trim()) return; try { tried.got = await api(`/api/site_lists?try=${encodeURIComponent(tried.name.trim())}`); } catch (x) { tried.got = { name: tried.name, good: false, say: x.message }; } redraw(); } },
        h("input", { value: tried.name, "aria-label": "Website to try", placeholder: "ebay.com", autocomplete: "off", oninput: (e) => { tried.name = e.target.value; } }), h("button", { type: "submit", class: "btn small" }, "Look"))) : "",
    h("div", { class: "row pad-y", style: "flex-wrap:wrap" }, box("name", "Name of your list", "Name"), box("url", "Address of your list", "https://, a website per line"),
      h("select", { "aria-label": "What stands on your list", onchange: (e) => { fresh.kind = e.target.value; } }, OWN.map(([id, text]) => h("option", { value: id, selected: id === fresh.kind }, text))),
      button("Add a list", async () => { if (await send({ add: fresh })) { fresh = { name: "", url: "", kind: "bad" }; redraw(); } })),
    any || st.busy ? h("div", { class: "row pad-y" }, st.busy ? button("Stop", () => send({ stop: true })) : button("Fetch all now", () => send({ fetch: "all" })), st.busy ? "" : button("Remove all fetched lists", () => send({ clear: true }))) : "")];
}
