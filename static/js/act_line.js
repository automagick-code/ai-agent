// One line of the log Activity: what was done in plain words, why it is worth a look, and what he can do about it.
import { h } from "./api.js";

const NAMES = { run_command: "Ran a command", write_file: "Wrote", edit_file: "Changed", delete: "Deleted", read_file: "Read", list_folder: "Looked into", search_files: "Searched files", find_files: "Looked for files", web_search: "Searched the web", web_fetch: "Read a web page", browser: "In the browser", computer: "Mouse and keyboard", phone: "Wrote to you outside", timer: "Timed job", setting: "Setting", tool: "Used a tool", program: "Background program", undo: "Took back", video: "Video", sandbox: "In the sandbox", code: "Looked at code", note: "Note", lesson: "Lesson" };
const leaf = (p) => p.split(/[\\/]/).pop(), folder = (p) => p.slice(0, p.length - leaf(p).length - 1);
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const few = (list) => `${list.slice(0, 2).map(leaf).join(", ")}${list.length > 2 ? ` and ${list.length - 2} more` : ""}`;

function short(r) {
  const f = r.files, bits = [["gone", "deleted"], ["changed", "changed"], ["made", "made"]].filter(([k]) => f[k]?.length).map(([k, say]) => `${say} ${few(f[k])}`);
  const name = NAMES[r.tool] || `Used ${r.tool.replaceAll("_", " ")}`;
  if (["write_file", "edit_file", "delete"].includes(r.tool) && bits.length) return bits.join(", ").replace(/^./, (c) => c.toUpperCase());
  return `${name}${r.subject ? ` (${r.subject})` : ""}: ${bits.length ? bits.join(", ") : r.what.split("\n")[0].slice(0, 90)}`;
}

/** For how much is it fine? */
function scopes(r, title, why) {
  const out = [["job", title, "In this job"]];
  if (why.folder) out.push(["folder", why.folder, `In ${why.folder}`]);
  if (r.subject) out.push([r.tool === "browser" ? "site" : "program", r.subject, `${r.tool === "browser" ? "On" : "In"} ${r.subject}`]);
  return [...out, ["all", "", "Everywhere"]];
}

/** how: { title, open: Set of what is unfolded, send(body) } */
export function row_(r, how) {
  const key = `act-${r.id}`, reds = r.level === 2, files = [["gone", "Deleted"], ["changed", "Changed"], ["made", "Made"]].flatMap(([k, say]) => (r.files[k] || []).map((p) => [k, say, p]));
  const pick = (w, always) => { const list = scopes(r, how.title, w); return h("select", { class: "act-pick", "aria-label": `${always ? "Always show" : "This is fine"}: ${w.say}`, onchange: (e) => { const s = list[Number(e.target.value)]; if (s) how.send({ [always ? "always" : "fine"]: { code: w.code, scope: s[0], value: s[1] } }); } }, h("option", { value: "" }, always ? "Always show me this\u2026" : "This is fine\u2026"), list.map((s, n) => h("option", { value: n }, s[2]))); };
  const by = { you: "You pressed Allow.", guard: "The security bot allowed it." }[r.allowed] || (r.ok || !r.tags.includes("refused") ? "Your permissions allow it." : "");
  return h("details", { class: `act-row l${r.level}${r.seen ? " seen" : ""}`, open: how.open.has(key), ontoggle: (e) => { if (e.target.open) how.open.add(key); else how.open.delete(key); } },
    h("summary", {}, h("i", { class: `act-dot l${r.level}` }), h("span", { class: "muted small act-time" }, clock(r.at)), h("span", { class: "act-what" }, short(r), r.why.length ? h("span", { class: reds ? "act-why" : "muted small" }, r.why.map((w) => w.say).join(" \u00b7 ")) : "")),
    h("div", { class: "act-in" },
      h("pre", {}, r.what), r.said ? h("div", { class: "muted small" }, r.said) : "",
      files.slice(0, 60).map(([k, say, p]) => h("div", { class: "row act-file" }, h("span", { class: "muted small" }, say), h("span", { class: "grow" }, p), r.undo ? button(k === "made" ? "Take away" : "Put back", () => how.send({ back: r.id, path: p })) : "", k !== "gone" ? button("Folder", () => how.send({ folder: folder(p) })) : "")),
      files.length > 60 ? h("div", { class: "muted small" }, `And ${files.length - 60} more.`) : "",
      h("div", { class: "muted small" }, [by, r.here ? "You were there." : "You were not there.", r.planned ? "Your words or the job flow name it." : "", r.more ? "This program may have done more than the app can see." : "", files.length && !r.undo ? "There is no copy, so it can not be put back." : ""].filter(Boolean).join(" ")),
      r.why.map((w) => h("div", { class: "row act-do" }, h("span", { class: "grow" }, w.say), pick(w, false), pick(w, true))),
      h("div", { class: "row" }, reds && !r.seen ? button("OK, seen", () => how.send({ seen: [r.id] }), "primary") : "", r.undo && files.length > 1 ? button("Put all of this back", () => how.send({ back: r.id })) : "")));
}
