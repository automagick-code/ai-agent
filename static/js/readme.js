// The description of a model (README.md on Hugging Face) as a clean page of the app's own: Markdown with HTML in it becomes elements. Only harmless tags and attributes are taken over; no scripts, no styles, no forms.
const TAGS = new Set("a b strong i em u s del code pre p br hr h1 h2 h3 h4 h5 h6 ul ol li table thead tbody tr th td blockquote details summary div span img sup sub center kbd dl dt dd".split(" "));
const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function inline(text) {
  const kept = [], keep = (html) => `\u0001${kept.push(html) - 1}\u0001`;
  return text.replace(/(`+)([\s\S]*?[^`])\1(?!`)/g, (_, t, code) => keep(`<code>${esc(code.trim())}</code>`))
    .replace(/<(https?:\/\/[^\s>]+)>/g, (_, u) => keep(`<a href="${esc(u)}">${esc(u)}</a>`))
    .replace(/!\[([^\]]*)\]\(\s*<?([^\s)>]+)>?[^)]*\)/g, (_, alt, src) => keep(`<img src="${esc(src)}" alt="${esc(alt).replace(/"/g, "")}">`))
    .replace(/\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*<?([^\s)>]+)>?[^)]*\)/g, (_, t, u) => `<a href="${esc(u)}">${t}</a>`)
    .replace(/\*\*([^\s*](?:[\s\S]*?[^\s])?)\*\*/g, "<b>$1</b>").replace(/__([^\s_](?:[\s\S]*?[^\s])?)__(?!\w)/g, "<b>$1</b>").replace(/(^|[^\w*])\*([^\s*](?:[^*]*[^\s*])?)\*(?!\w)/g, "$1<i>$2</i>").replace(/(^|[^\w])_([^\s_](?:[^_]*[^\s_])?)_(?!\w)/g, "$1<i>$2</i>").replace(/~~(.+?)~~/g, "<s>$1</s>")
    .replace(/\u0001(\d+)\u0001/g, (_, n) => kept[n]).replace(/\u0001(\d+)\u0001/g, (_, n) => kept[n]);
}
const cells = (line) => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => inline(c.trim().replace(/\\\|/g, "|")));
const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;

/** Markdown to HTML; what is HTML already stays as it is. */
export function html(source) {
  const lines = source.replace(/\r/g, "").replace(/^\uFEFF?---\n[\s\S]*?\n---\n/, "").replace(/<!--[\s\S]*?-->/g, "").split("\n"), out = [];
  let para = [];
  const flush = () => { if (para.length) out.push(/^\s*<(?:div|p|center|table|details|h\d|ul|img|hr|\/)/i.test(para[0]) ? inline(para.join("\n")) : `<p>${inline(para.join("\n"))}</p>`); para = []; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i], fence = line.match(/^\s*(```+|~~~+)/);
    if (fence) { flush(); const code = []; while (++i < lines.length && !lines[i].trim().startsWith(fence[1])) code.push(lines[i]); out.push(`<pre>${esc(code.join("\n"))}</pre>`); continue; }
    const title = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*$/);
    if (title) { flush(); out.push(`<h${title[1].length}>${inline(title[2])}</h${title[1].length}>`); continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push("<hr>"); continue; }
    if (line.includes("|") && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] || "") && lines[i + 1].includes("-")) {
      flush(); const rows = [`<tr>${cells(line).map((c) => `<th>${c}</th>`).join("")}</tr>`];
      for (i += 2; i < lines.length && lines[i].includes("|") && lines[i].trim(); i++) rows.push(`<tr>${cells(lines[i]).map((c) => `<td>${c}</td>`).join("")}</tr>`);
      i--; out.push(`<table>${rows.join("")}</table>`); continue;
    }
    if (/^\s{0,3}>/.test(line)) { flush(); const quote = []; for (; i < lines.length && /^\s{0,3}>/.test(lines[i]); i++) quote.push(lines[i].replace(/^\s{0,3}>\s?/, "").replace(/^\[!(\w+)\]\s*$/, "**$1**\n")); i--; out.push(`<blockquote>${html(quote.join("\n"))}</blockquote>`); continue; }
    if (ITEM.test(line)) { flush(); const block = []; for (; i < lines.length && (ITEM.test(lines[i]) || /^\s{2,}\S/.test(lines[i]) || !lines[i].trim() && (ITEM.test(lines[i + 1] || "") || /^\s{2,}\S/.test(lines[i + 1] || ""))); i++) block.push(lines[i]); i--; out.push(list(block)); continue; }
    if (!line.trim()) flush(); else para.push(line);
  }
  flush();
  return out.join("\n");
}
function list(block) {
  const first = block[0].match(ITEM), deep = first[1].length, items = [];
  for (const line of block) { const m = line.match(ITEM); if (m && m[1].length <= deep + 1) items.push([m[3]]); else items.at(-1).push(line.slice(Math.min(line.length - line.trimStart().length, deep + (first[2].length + 1)))); }
  const tag = /\d/.test(first[2]) ? "ol" : "ul";
  return `<${tag}>${items.map((x) => `<li>${x.length > 1 ? `${inline(x[0])}\n${html(x.slice(1).join("\n"))}` : inline(x[0])}</li>`).join("")}</${tag}>`;
}

/** Elements for the page. base: where relative links and pictures of this model lie. */
export function render(source, repo) {
  const page = new DOMParser().parseFromString(html(source), "text/html"), at = `https://huggingface.co/${repo}/`;
  const link = (v, kind) => { try { const u = new URL(v, `${at}${kind}/main/`); return /^https?:$/.test(u.protocol) ? u.href : ""; } catch { return ""; } };
  const copy = (node) => {
    if (node.nodeType === 3) return [document.createTextNode(node.data)];
    if (node.nodeType !== 1 || /^(script|style|svg|iframe|object|form|input|button|select|textarea|template|noscript|video|audio)$/i.test(node.tagName)) return [];
    const inside = [...node.childNodes].flatMap(copy), tag = node.tagName.toLowerCase();
    if (!TAGS.has(tag)) return inside;
    const el = document.createElement(tag === "h1" ? "h2" : tag);
    if (tag === "a") { const to = (node.getAttribute("href") || "").startsWith("#") ? "" : link(node.getAttribute("href") || "", "blob"); if (!to) return inside; el.href = to; el.target = "_blank"; el.rel = "noopener noreferrer"; }
    if (tag === "img") { const src = link(node.getAttribute("src") || "", "resolve"); if (!src) return []; el.referrerPolicy = "no-referrer"; el.loading = "lazy"; el.alt = node.getAttribute("alt") || ""; el.onerror = () => el.remove(); el.src = src; for (const k of ["width", "height"]) if (/^\d+%?$/.test(node.getAttribute(k) || "")) el.setAttribute(k, node.getAttribute(k)); }
    for (const k of ["colspan", "rowspan"]) if (/^\d+$/.test(node.getAttribute(k) || "")) el.setAttribute(k, node.getAttribute(k));
    el.append(...inside);
    if (tag === "table") { const wrap = document.createElement("div"); wrap.className = "md-table"; wrap.append(el); return [wrap]; }
    return [el];
  };
  return [...page.body.childNodes].flatMap(copy);
}
