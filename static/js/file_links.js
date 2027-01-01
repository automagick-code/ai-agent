// Everything in the chat that is a file or an address is a link (his word 01-01 14:18). A click on a file opens it with its own program; what can run only shows its folder (web/api_files.py).
import { api, h } from "./api.js";
import { render } from "./md.js";

const ENDS = "csv|tsv|xlsx|ods|docx|odt|pptx|pdf|md|txt|log|json|png|jpe?g|webp|gif|svg|html?|py|js|ts|css|ps1|bat|cmd|sql|ya?ml|toml|ini|xml|srt|mp[34]|wav|mkv|webm|epub|zip|7z|exe|msi|db|sqlite";
const FILE = new RegExp(`^(?:[A-Za-z]:[\\\\/]|\\.{0,2}[\\\\/])?[^<>:"|?*\\n]{1,300}\\.(?:${ENDS})$`, "i");
/** In running text: a whole Windows path, or a name without blanks. */
const FIND = new RegExp(`(https?:\\/\\/[^\\s<>|)\\]"'\`*]*[^\\s<>|)\\]"'\`*.,;:!?])|([A-Za-z]:\\\\[^<>:"|?*\\n]+?\\.(?:${ENDS}))(?![\\w])|(?<![\\w./\\\\@-])((?:[\\w-]+[\\\\/])*[\\w-][\\w.-]*\\.(?:${ENDS}))(?![\\w/\\\\]|\\.\\w)`, "gi");
let chatOf = () => "";
export const start = (now) => { chatOf = now; };
export const isFile = (text) => FILE.test(text) && !/^\.\w+$/.test(text);

/** One file as a link. label: what stands there. */
export function file(path, label = path) {
  const el = h("a", { href: "#", class: "file-link", title: `Open ${path}`, onclick: async (e) => {
    e.preventDefault(); e.stopPropagation();
    try { const got = await api("/api/files", { do: "open", path, chat: chatOf() }); if (got.folder) say(el, "Its folder is open. Files that can run are not started from here."); } catch (x) { say(el, x.message); }
  } }, label);
  return el;
}
function say(el, text) { const note = h("span", { class: "muted small file-note", role: "status" }, ` ${text}`); el.after(note); setTimeout(() => note.remove(), 6000); }

/** Plain text with its addresses and files as links. */
export function linked(text) {
  const out = []; let at = 0;
  for (const m of String(text).matchAll(FIND)) {
    out.push(text.slice(at, m.index), m[1] ? h("a", { href: m[1], target: "_blank", rel: "noopener" }, m[1].length > 100 ? `${m[1].replace(/^https?:\/\//, "").slice(0, 90)}\u2026` : m[1]) : file(m[2] || m[3]));
    at = m.index + m[0].length;
  }
  out.push(text.slice(at));
  return out.filter((x) => x !== "");
}

const SHOWS = /\.(?:md|txt|csv|tsv|xlsx|json|log)$/i, leaf = (p) => p.split(/[\\/]/).pop();
const table = (d) => h("div", { class: "run-table" }, d.rows.length ? h("table", { class: "small" }, h("tbody", {}, d.rows.map((r, n) => h("tr", {}, r.map((c) => h(n ? "td" : "th", {}, ...linked(c))))))) : h("div", { class: "muted small" }, "The table is empty."), d.more ? h("div", { class: "muted small" }, `And ${d.more} more rows. A click on the name opens all of them.`) : "");
/** The files of a reply, each to open, and what can be read right here. open: show the first one at once, because the answer stands in it. */
export function files(paths, open) {
  const first = open ? paths.find((p) => /\.(?:md|txt)$/i.test(p)) || paths.find((p) => SHOWS.test(p)) : "";
  return h("div", { class: "made-files" }, paths.slice(0, 12).map((p) => {
    const under = h("div", {});
    const show = async () => {
      if (under.childElementCount) return under.replaceChildren();
      try { const d = await api("/api/files", { do: "show", path: p, chat: chatOf() }); under.replaceChildren(d.kind === "table" ? table(d) : d.kind === "md" ? h("div", { class: "text md file-text" }, ...render(d.text, { chat: true })) : h("pre", { class: "file-text" }, d.text), d.more && d.kind !== "table" ? h("div", { class: "muted small" }, "It goes on. A click on the name opens all of it.") : ""); }
      catch (e) { under.replaceChildren(h("div", { class: "muted small" }, e.message)); }
    };
    if (p === first) setTimeout(show);
    return h("div", {}, h("div", { class: "row small" }, file(p, leaf(p)), SHOWS.test(p) ? h("button", { type: "button", class: "link", onclick: show }, "Show here") : ""), under);
  }), paths.length > 12 ? h("div", { class: "muted small" }, `and ${paths.length - 12} more`) : "");
}
/** Is the answer only "I made you a file"? Short words, and what was made is something to read, no program. */
export const answerInFile = (m) => m.changed.files.length <= 4 && m.changed.files.some((p) => SHOWS.test(p)) && !m.changed.files.some((p) => /\.(?:py|js|ts|css|html?|ps1|bat|c|cpp|cs|java|go|rs)$/i.test(p)) && String(m.content || "").trim().length < 900 && !/\n\s*\|.*\|/.test(m.content || "");
