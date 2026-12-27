// Page "Videos": the lists. What is there twice, what goes where, all videos with their summaries, and the edit lists.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head } from "./opts.js";
import { button } from "./videos.js";

let copies = null, plan = null, videos = null, lists = null, find = "", ticked = new Set(), open = {}, more = {};
export const freshLists = () => { copies = plan = lists = null; videos = null; ticked = new Set(); more = {}; };
export const forgetLists = freshLists;
export const size = (n) => (n >= 1e8 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e5 ? (n / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB");
export const clock = (t) => { t = Math.floor(t || 0); const two = (n) => String(n).padStart(2, "0"); return t >= 3600 ? `${Math.floor(t / 3600)}:${two(Math.floor(t / 60) % 60)}:${two(t % 60)}` : `${Math.floor(t / 60)}:${two(t % 60)}`; };
const count = (n) => `${n.toLocaleString()} file${n === 1 ? "" : "s"}`;
const path = (p) => h("span", { style: "overflow-wrap: anywhere" }, p), muted = (...x) => h("div", { class: "muted small" }, ...x);
const text = (...x) => h("div", { class: "perm-text" }, ...x);
const fold = (key, title, inside, redraw) => { const d = h("details", { class: "perm-card", open: Boolean(open[key]) }, h("summary", {}, title)); if (open[key]) d.append(...inside()); d.ontoggle = () => { if (d.open !== Boolean(open[key])) { open[key] = d.open; redraw(); } }; return d; };
const need = (now, url, put, redraw) => { if (!now) api(url).then((d) => { put(d); redraw(); }).catch((e) => { put({ error: e.message }); redraw(); }); return now; };

export function copiesBox(s, act, redraw) {
  if (!s.copies || s.job?.running) return [];
  const d = need(copies, "/api/video/copies", (x) => { copies = x; }, redraw);
  if (!d || d.error) return [];
  const every = d.groups.filter((g) => !g.linked).flatMap((g) => g.copies), chosen = d.groups.flatMap((g) => g.copies.filter((c) => ticked.has(c)).map(() => g.size));
  const box = (paths) => h("input", { type: "checkbox", checked: paths.every((p) => ticked.has(p)), "aria-label": "Choose " + paths[0], onchange: (e) => { paths.forEach((p) => (e.target.checked ? ticked.add(p) : ticked.delete(p))); redraw(); } });
  const trash = async () => {
    const list = every.filter((p) => ticked.has(p));
    if (await ask(`Put ${list.length} copies into the trash (${size(chosen.reduce((a, b) => a + b, 0))})?\nThe one that looks like the original stays each time. Before each one it is checked again that the original is there and is the same. You can put them back for a while: Permissions, Undo and trash. How long, and how much it keeps, is set there; the space is only free after that.`, "To the trash")) act({ do: "trash", paths: list });
  };
  const files = () => [h("div", { class: "row" }, button(ticked.size ? "Choose none" : d.more ? "Choose all copies shown here" : "Choose all copies", () => { ticked = ticked.size ? new Set() : new Set(every); redraw(); }), ticked.size ? button(`To the trash (${chosen.length}, ${size(chosen.reduce((a, b) => a + b, 0))})`, trash, "primary") : ""),
    ...d.groups.map((g) => h("div", { class: "perm-row" }, text(h("b", {}, path(g.keep)), muted(`${size(g.size)}, stays`), ...g.copies.map((c) => h("label", { class: "voice-model small", style: "display: flex; align-items: center; gap: 9px; padding: 3px 0" }, g.linked ? "" : box([c]), path(c), g.linked ? h("span", { class: "muted" }, " a second name of the same file, takes no space") : ""))))),
    d.more ? muted(`${d.more} more groups stand in the file copies.csv.`) : ""];
  const plain = (rows) => () => rows.map(([a, ...b]) => h("div", { class: "perm-row" }, text(h("b", {}, path(a)), ...b.map((x) => muted(path(x))))));
  return [head("Copies", "", "First the one that looks like the original: no \"copy\" in its path, not buried deep, the oldest. All the same it is only a guess which one you want to keep, so look before you choose."),
    h("div", { class: "perm-card pad" }, `${d.files.toLocaleString()} files looked at, ${size(d.bytes)}. `, d.extra ? h("b", {}, `${size(d.extra)} are extra copies.`) : "No two were identical.", muted(`${d.looked.join(", ")}, ${new Date(d.at * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}. The whole list for Excel: copies.csv in ${s.out}.`), d.missing ? muted(`${d.missing} could not be read or lie only in the cloud, such as ${d.missed[0]}`) : ""),
    d.folders.length ? fold("folders", `Whole folders that are copies (${d.folders.length})`, plain(d.folders.map((t) => [t.keep, `${count(t.files)}, ${size(t.size)}. Copies:`, ...t.copies])), redraw) : "",
    d.only.length ? fold("only", `Folders in which every file is also somewhere else (${d.only.length})`, plain(d.only.map((o) => [o.folder, `${count(o.files)}, ${size(o.size)}`])), redraw) : "",
    d.groups.length ? fold("files", `Identical files (${d.groups.length + d.more})`, files, redraw) : "",
    d.alike.length ? fold("alike", `Look the same, only a guess (${d.alike.length})`, plain(d.alike.map((g) => [g.keep, ...g.copies.map((c) => `${c.path}: ${c.why}`)])), redraw) : ""];
}

export function planBox(s, act, redraw) {
  if (!s.sorted || s.job?.running) return [];
  const d = need(plan, "/api/video/plan", (x) => { plan = x; }, redraw);
  if (!d) return [];
  if (d.error) return [head("What goes where", ""), h("div", { class: "warn small" }, d.error)];
  const groups = Map.groupBy ? [...Map.groupBy(d.rows, (r) => r.folder)] : [[`${d.rows.length} videos`, d.rows]];
  return [head("What goes where", button(`Move ${count(d.rows.length)}`, async () => await ask(`Move ${count(d.rows.length)}?\nEach goes into the folder in the table. Undo puts them back.`, "Move") && act({ do: "move" }), "primary")),
    ...groups.map(([name, rows]) => fold("to:" + name, `${name} (${rows.length})`, () => rows.map((r) => h("div", { class: "perm-row" }, text(h("b", {}, r.name), muted(path(r.from))))), redraw)), muted("To change it, say so in a chat, or edit ", path(d.file))];
}

export function videosBox(redraw, tell) {
  const d = need(videos, "/api/video/list?find=" + encodeURIComponent(find), (x) => { videos = x; }, redraw);
  const search = h("input", { type: "search", value: find, placeholder: "Search titles, summaries and what is said", "aria-label": "Search the videos", style: "width: 320px; max-width: 100%", onchange: (e) => { find = e.target.value; videos = null; redraw(); } });
  const one = (r) => {
    const row = h("details", { class: "flow", open: Boolean(open[r.id]) }, h("summary", {}, h("b", {}, r.title || r.name), h("span", { class: "muted small" }, `  ${clock(r.length)}, ${size(r.size)}${r.kind ? ", " + r.kind : ", not summed up yet"}${r.copies ? `, ${r.copies + 1} times there` : ""}`)), r.summary ? h("div", { class: "small" }, r.summary) : "", ...(open[r.id] ? details(r, redraw, tell) : []));
    row.ontoggle = () => { if (row.open !== Boolean(open[r.id])) { open[r.id] = row.open; redraw(); } };
    return row;
  };
  return [head(`Your videos${d?.count ? ` (${d.count})` : ""}`, d?.count || find ? search : ""), h("div", { class: "perm-card" }, !d ? muted("Loading\u2026") : d.error ? h("div", { class: "warn small" }, d.error) : d.rows.length ? d.rows.map(one) : h("div", { class: "muted small pad-y" }, find ? "None has these words." : "None yet. Choose a folder above and press \"Look at the videos\".")),
    d?.count > 300 ? muted("The first 300. Search for the others.") : ""];
}

function details(r, redraw, tell) {
  const d = more[r.id];
  if (!d) { more[r.id] = {}; api("/api/video/one?id=" + encodeURIComponent(r.id)).then((x) => { more[r.id] = x; redraw(); }).catch((e) => tell(e.message, true)); return [muted("Loading\u2026")]; }
  if (!d.facts) return [muted("Loading\u2026")];
  const f = d.facts;
  return [d.picture ? h("img", { src: d.picture, alt: "A picture out of the video", style: "max-width: 320px; width: 100%; border-radius: 12px; margin: 8px 0; display: block" }) : "", ...d.paths.map((p) => muted(path(p))), d.paths.length ? "" : muted("Not found any more at the place where it was. Look through its folder again."),
    muted(`${f.width}x${f.height}, ${f.fps} pictures a second, ${f.video}, sound: ${f.sound || "none"}, ${f.date}${r.tags.length ? ". " + r.tags.join(", ") : ""}`),
    d.about?.topics?.length ? h("div", {}, d.about.topics.map((t) => h("div", { class: "small" }, h("b", {}, `${clock(t.at)}  ${t.title}: `), t.about))) : "",
    d.pictures.length ? h("details", {}, h("summary", {}, `What was seen (${d.pictures.length})`), d.pictures.map((p) => h("div", { class: "small" }, h("b", {}, clock(p.at) + "  "), p.seen))) : "",
    d.text ? h("details", {}, h("summary", {}, "What is said"), h("pre", { style: "white-space: pre-wrap; max-height: 340px; overflow: auto" }, d.text)) : ""];
}

export function listsBox(busy, redraw, tell, started) {
  const d = need(lists, "/api/video/lists", (x) => { lists = x; }, redraw);
  if (!d?.rows?.length) return [];
  const go = async (body) => { try { await api("/api/video/lists", body); started(await api("/api/video")); tell(""); } catch (e) { tell(e.message, true); } };
  return [head("Edit lists", "", "An edit list says which pieces of which videos make a clip. The model writes them (\"make edit lists of this video, one clip per topic\"); you can change them in a chat or as a text file. For DaVinci Resolve: a folder with the timeline as FCPXML and EDL, to finish it by hand. The free Resolve can not be started or steered by other programs."),
    h("div", { class: "perm-card" }, d.rows.map((r) => h("div", { class: "perm-row" }, text(h("b", {}, r.name), muted(r.problem || `${r.pieces} piece${r.pieces === 1 ? "" : "s"}, ${clock(r.length)}`)), r.problem ? "" : h("span", { class: "answer-wrap" }, button("For DaVinci Resolve", () => go({ resolve: r.path }), "", busy), button("Make the clip", () => go({ make: r.path }), "primary", busy))))),
    muted("Clips and lists: ", path(d.folder))];
}
