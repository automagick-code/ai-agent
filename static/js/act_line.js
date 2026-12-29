// One line of the log Activity: what was done in plain words, why it is worth a look, and what he can do about it.
import { h } from "./api.js";

const NAMES = { run_command: "Ran a command", write_file: "Wrote", edit_file: "Changed", delete: "Deleted", read_file: "Read", list_folder: "Looked into", search_files: "Searched files", find_files: "Looked for files", web_search: "Searched the web", web_fetch: "Read a web page", browser: "In the browser", computer: "Mouse and keyboard", phone: "Wrote to you outside", timer: "Timed job", setting: "Setting", tool: "Used a tool", program: "Background program", undo: "Took back", video: "Video", sandbox: "In the sandbox", code: "Looked at code", note: "Note", lesson: "Lesson" };
export const called = (tool) => NAMES[tool] || `Used ${tool.replaceAll("_", " ")}`;
const leaf = (p) => p.split(/[\\/]/).pop(), folder = (p) => p.slice(0, p.length - leaf(p).length - 1);
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const few = (list) => `${list.slice(0, 2).map(leaf).join(", ")}${list.length > 2 ? ` and ${list.length - 2} more` : ""}`;

function short(r) {
  const f = r.files, bits = [["gone", "deleted"], ["changed", "changed"], ["made", "made"]].filter(([k]) => f[k]?.length).map(([k, say]) => `${say} ${few(f[k])}`);
  const name = called(r.tool), up = (t) => t.replace(/^./, (c) => c.toUpperCase());
  if (r.tool === "browser" && r.subject) return `${r.subject.replace(/^www\./, "")}: ${r.ok ? "" : "did not work: "}${r.what.split("\n")[0].slice(0, 160)}`;
  if (r.tool === "computer" && !/ · |^[a-z]+$/.test(r.what)) return `${up(r.what.split("\n")[0].slice(0, 160))}${r.subject && !r.what.includes(" in \"") ? ` (${r.subject})` : ""}`;
  if (["write_file", "edit_file", "delete"].includes(r.tool) && bits.length) return bits.join(", ").replace(/^./, (c) => c.toUpperCase());
  return `${name}${r.subject ? ` (${r.subject})` : ""}: ${bits.length ? bits.join(", ") : r.what.split("\n")[0].slice(0, 90)}`;
}

/** Why it did not work, for him (core/why_not.py). */
export const whyNot = (r) => (r.ok || r.tags.includes("refused") ? "" : `Did not work${r.not ? `: ${r.not}` : ""}`);

/** For how much is it fine? */
function scopes(r, title, why) {
  const out = [["job", title, "In this job"]];
  if (why.folder) out.push(["folder", why.folder, `In ${why.folder}`]);
  if (r.subject) out.push([r.tool === "browser" ? "site" : "program", r.subject, `${r.tool === "browser" ? "On" : "In"} ${r.subject}`]);
  return [...out, ["all", "", "Everywhere"]];
}

/** One click takes it off the list, without opening it first; also what is not red (his word 12-28 21:49). */
/** The page it happened on, to open and look at himself. */
const page = (r) => (/^https?:/.test(r.files.url || "") ? h("a", { class: "small act-page", href: r.files.url, target: "_blank", rel: "noreferrer", title: r.files.url }, "Open the page") : "");
const tick = (ids, how) => h("button", { type: "button", class: "act-ok", title: "OK, seen", "aria-label": "OK, seen", onclick: (e) => { e.preventDefault(); e.stopPropagation(); how.send({ seen: ids }); } }, "\u2713");

/** Steps on the same website, or in the same program, one after the other are one line: "newegg.com: 12 steps", and inside it each is a sentence. */
export function rows(list, how) {
  const out = [], same = (a, b) => a.tool === b.tool && ["browser", "computer"].includes(a.tool) && a.subject === b.subject && !b.why.some((w) => w.code === "site_deed") && a.level === b.level && a.seen === b.seen && a.title === b.title;
  for (const r of list) { const end = out[out.length - 1]; if (end && same(end[0], r) && !end[0].why.some((w) => w.code === "site_deed")) end.push(r); else out.push([r]); }
  return out.map((g) => (g.length < 2 ? row_(g[0], { ...how, title: g[0].title || how.title }) : group(g, how)));
}

function group(g, how) {
  const r = g[0], key = `group-${Math.min(...g.map((x) => x.id))}`, reds = r.level === 2, say = (x) => x.what.split("\n")[0].slice(0, 200), acts = g.map((x) => say(x) + (x.ok ? "" : " (did not work)")).filter((t) => !/^(read|looked at|waited|scrolled)/.test(t));
  return h("details", { class: `act-row l${r.level}${r.seen ? " seen" : ""}`, open: how.open.has(key), ontoggle: (e) => { if (e.target.open) how.open.add(key); else how.open.delete(key); } },
    h("summary", {}, h("i", { class: `act-dot l${r.level}` }), h("span", { class: "muted small act-time" }, clock(r.at)), h("span", { class: "act-what" }, `${r.subject.replace(/^www\./, "") || called(r.tool)}: ${g.length} steps`, h("span", { class: "muted small" }, (acts.length ? acts : g.map(say)).slice(0, 3).join("; "))), r.seen ? "" : tick(g.map((x) => x.id), how)),
    h("ol", { class: "act-in act-steps" }, g.map((x) => h("li", {}, h("span", { class: "muted small" }, `${clock(x.at)}  `), say(x), x.files.pic ? h("img", { src: `data:image/jpeg;base64,${x.files.pic}`, alt: "the button it pressed" }) : "", " ", page(x), x.ok ? "" : h("div", { class: "act-why" }, whyNot(x))))),
    r.why.length ? h("div", { class: "muted small" }, r.why.map((w) => w.say).join(" \u00b7 ")) : "");
}

/** how: { title, open: Set of what is unfolded, send(body) } */
export function row_(r, how) {
  const key = `act-${r.id}`, reds = r.level === 2, bad = whyNot(r), why = bad ? r.why.filter((w) => !["site", "site_first", "program", "program_first"].includes(w.code)) : r.why, files = [["gone", "Deleted"], ["changed", "Changed"], ["made", "Made"]].flatMap(([k, say]) => (r.files[k] || []).map((p) => [k, say, p]));
  const pick = (w, always) => { const list = scopes(r, how.title, w); return h("select", { class: "act-pick", "aria-label": `${always ? "Always show" : "This is fine"}: ${w.say}`, onchange: (e) => { const s = list[Number(e.target.value)]; if (s) how.send({ [always ? "always" : "fine"]: { code: w.code, scope: s[0], value: s[1] } }); } }, h("option", { value: "" }, always ? "Always show me this\u2026" : "This is fine\u2026"), list.map((s, n) => h("option", { value: n }, s[2]))); };
  const by = { you: "You pressed Allow.", guard: "The security bot allowed it." }[r.allowed] || (r.ok || !r.tags.includes("refused") ? "Your permissions allow it." : "");
  return h("details", { class: `act-row l${r.level}${r.seen ? " seen" : ""}`, open: how.open.has(key), ontoggle: (e) => { if (e.target.open) how.open.add(key); else how.open.delete(key); } },
    h("summary", {}, h("i", { class: `act-dot l${r.level}` }), h("span", { class: "muted small act-time" }, clock(r.at)), h("span", { class: "act-what" }, short(r), bad ? h("span", { class: "act-why" }, bad) : "", why.length ? h("span", { class: reds ? "act-why" : "muted small" }, why.map((w) => w.say).join(" \u00b7 ")) : ""), r.seen ? "" : tick([r.id], how)),
    h("div", { class: "act-in" },
      h("pre", {}, r.what), r.files.pic ? h("img", { class: "act-pic", src: `data:image/jpeg;base64,${r.files.pic}`, alt: "the button it pressed" }) : "", page(r), r.said ? h("details", { class: "small seen-page" }, h("summary", {}, "What the model was told"), h("div", { class: "muted" }, r.said)) : "",
      files.slice(0, 60).map(([k, say, p]) => h("div", { class: "row act-file" }, h("span", { class: "muted small" }, say), h("span", { class: "grow", title: p }, h("b", {}, leaf(p)), h("div", { class: "muted small" }, folder(p))), r.undo ? button(k === "made" ? "Take away" : "Put back", () => how.send({ back: r.id, path: p })) : "", k !== "gone" ? button("Folder", () => how.send({ folder: folder(p) })) : "")),
      files.length > 60 ? h("div", { class: "muted small" }, `And ${files.length - 60} more.`) : "",
      h("div", { class: "muted small" }, [by, r.here ? "You were there." : "You were not there.", r.planned ? "Your words or the job flow name it." : "", r.more ? "This program may have done more than the app can see." : "", files.length && !r.undo ? "There is no copy, so it can not be put back." : ""].filter(Boolean).join(" ")),
      why.map((w) => h("div", { class: "row act-do" }, h("span", { class: "grow" }, w.say), pick(w, false), pick(w, true))),
      h("div", { class: "row" }, reds && !r.seen ? button("OK, seen", () => how.send({ seen: [r.id] }), "primary") : "", r.undo && files.length > 1 ? button("Put all of this back", () => how.send({ back: r.id })) : "")));
}
