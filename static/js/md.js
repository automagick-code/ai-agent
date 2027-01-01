// A small, safe Markdown reader for model cards: builds elements, never injects HTML.
import { h } from "./api.js";
import { file, isFile, linked } from "./file_links.js";

let inChat = false;
function inline(text) {
  const out = [];
  const pattern = /\[([^\]]*)\]\((https?:\/\/[^)\s]+)[^)]*\)|\*\*([^*]+)\*\*|`([^`]+)`|(https?:\/\/[^\s<>|)\]"'`*]*[^\s<>|)\]"'`*.,;:!?])/g;
  let at = 0, m;
  while ((m = pattern.exec(text))) {
    out.push(...plain(text.slice(at, m.index)));
    if (m[2]) out.push(h("a", { href: m[2], target: "_blank", rel: "noopener" }, m[1] || m[2]));
    else if (m[3]) out.push(h("b", {}, m[3]));
    else if (m[5] || /^https?:\/\/\S+$/.test(m[4])) out.push(address(m[5] || m[4]));
    else out.push(h("code", {}, inChat && isFile(m[4]) ? file(m[4]) : m[4]));
    at = pattern.lastIndex;
  }
  out.push(...plain(text.slice(at)));
  return out.filter((x) => x !== "");
}

const plain = (text) => (inChat ? linked(text) : [text]);

/** A bare address: it opens in his browser, and stands there without its long tail (his word 12-29 00:18: "they're not hyperlinks"). */
const address = (url) => h("a", { href: url, target: "_blank", rel: "noopener", title: url }, url.length > 90 ? `${url.replace(/^https?:\/\//, "").slice(0, 80)}\u2026` : url);

const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

/** chat: a reply of the model: what looks like a tag stays, and a list keeps its numbers. */
export function render(source, { chat = false } = {}) {
  const text = chat ? source.replace(/\r/g, "") : source.replace(/^---[\s\S]*?\n---\n/, "").replace(/\r/g, "")
    .replace(/<!--[\s\S]*?-->/g, "").replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\[\s*\]\([^)]*\)/g, "");
  inChat = chat;
  const lines = text.split("\n");
  const out = [];
  let list = null;
  for (let i = 0; i < lines.length; i++) {
    let line = lines[i];
    if (line.trimStart().startsWith("```")) {
      const code = [];
      while (++i < lines.length && !lines[i].trimStart().startsWith("```")) code.push(lines[i]);
      out.push(h("pre", {}, code.join("\n"))); list = null; continue;
    }
    line = (chat ? line : line.replace(/<\/?[a-zA-Z][^>]*>/g, "")).trim();
    if (line.startsWith("|") && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1] || "")) {
      const head = h("tr", {}, cells(line).map((c) => h("th", {}, inline(c))));
      const rows = [head];
      for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) rows.push(h("tr", {}, cells(lines[i]).map((c) => h("td", {}, inline(c)))));
      i--; out.push(h("div", { class: "md-table" }, h("table", {}, rows))); list = null; continue;
    }
    const title = line.match(/^(#{1,6})\s+(.*)/);
    const item = line.match(/^(?:[-*+]|\d+\.)\s+(.*)/);
    if (item) {
      const ordered = chat && /^\d/.test(line);
      if (!list || (list.tagName === "OL") !== ordered) { list = h(ordered ? "ol" : "ul", ordered ? { start: parseInt(line, 10) } : {}); out.push(list); }
      list.append(h("li", {}, inline(item[1]))); continue;
    }
    if (chat && !line && list && /^\s*(?:[-*+]|\d+\.)\s/.test(lines[i + 1] || "")) continue;
    list = null;
    if (title) out.push(h(title[1].length < 3 ? "h2" : "h3", {}, inline(title[2])));
    else if (line && !/^[-*_]{3,}$/.test(line)) out.push(h("p", {}, inline(line.replace(/^>\s?/, ""))));
  }
  return out;
}
