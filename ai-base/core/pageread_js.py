"""The script that turns a finished page into text (written like a README, so modelpage.find() can read it), pictures and links. Runs in the page."""

# Opens what is folded in, and scrolls through once so that lazy pictures load. Returns the page's height.
UNFOLD = """(async () => { document.querySelectorAll("details").forEach((d) => { d.open = true; });
  document.querySelectorAll("img[loading=lazy]").forEach((i) => { i.loading = "eager"; });
  const all = document.scrollingElement || document.documentElement;
  for (let y = 0, n = 0; y < all.scrollHeight && n < 60; y += innerHeight, n++) { scrollTo(0, y); await new Promise((ok) => setTimeout(ok, 60)); }
  scrollTo(0, 0);
  await Promise.race([Promise.all([...document.images].filter((i) => !i.complete).map((i) => new Promise((ok) => { i.onload = i.onerror = ok; }))), new Promise((ok) => setTimeout(ok, 6000))]);
  return all.scrollHeight; })()"""

SETTLED = """(() => document.readyState === "complete" ? (document.body ? document.body.innerText.length : 0) : -1)()"""

COLLECT = r"""(() => {
  const size = (e) => (e.textContent || "").length;
  const pick = (list) => [...document.querySelectorAll(list)].sort((a, b) => size(b) - size(a))[0];
  let root = pick(".model-card-content, .hf-sanitized, .prose");
  if (!root || size(root) < 200) root = pick("article") || pick("main, [role=main]") || document.body;
  const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "NAV", "FOOTER", "TEMPLATE", "IFRAME", "BUTTON", "SELECT", "TEXTAREA"]);
  const BLOCK = new Set(["P", "DIV", "SECTION", "ARTICLE", "UL", "OL", "LI", "DETAILS", "SUMMARY", "BLOCKQUOTE", "FIGURE", "FIGCAPTION", "HR", "DL", "DT", "DD"]);
  const flat = (s) => String(s || "").replace(/\s+/g, " ").trim();
  const out = [], pictures = [], links = [];
  let heading = "", lead = "";
  const put = (s) => out.push(s);
  const cell = (c) => { const k = c.cloneNode(true); k.querySelectorAll("br").forEach((b) => b.replaceWith(" ")); k.querySelectorAll("script,style,svg").forEach((b) => b.remove()); return flat(k.textContent).replace(/\|/g, "/"); };
  const picture = (e) => {
    const r = e.getBoundingClientRect(), src = e.currentSrc || e.src || "", alt = flat(e.alt || e.getAttribute("aria-label") || "");
    if (r.width < 180 || r.height < 60 || r.width * r.height < 30000) return;
    if (/shields\.io|badge|avatar|logo|discord|favicon|banner|made.?with|emoji/i.test(src.split("?")[0].split("/").slice(-2).join("/") + " " + alt) || /img\.shields\.io/.test(src)) return;
    const cap = e.closest("figure")?.querySelector("figcaption");
    pictures.push({ x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, natural: e.naturalWidth || 0, alt, src: src.startsWith("data:") ? "" : src.slice(0, 500), heading, lead: flat(cap?.textContent || lead).slice(0, 200) });
    put("\n[picture " + pictures.length + (alt ? ": " + alt : "") + "]\n");
  };
  const code = (e) => {
    e.querySelectorAll("button").forEach((b) => b.remove());
    let t = e.innerText || "";
    if (!t.includes("\n")) { const rows = [...(e.querySelector("code") || e).children]; if (rows.length > 1 && rows.every((r) => !r.textContent.includes("\n")) && rows.some((r) => /line|row/i.test(r.className))) t = rows.map((r) => r.textContent).join("\n"); }
    if (!t) t = e.textContent;
    put("\n```\n" + t.replace(/\u00a0/g, " ").replace(/\n+$/, "") + "\n```\n");
  };
  const table = (e) => {
    put("\n");
    for (const tr of e.rows) if (tr.cells.length) { const c = [...tr.cells].map(cell); put("| " + c.join(" | ") + " |\n"); if (tr === e.rows[0]) put("|" + c.map(() => "---|").join("") + "\n"); }
    e.querySelectorAll("img").forEach(picture);
    put("\n");
  };
  const walk = (n) => {
    if (n.nodeType === 3) return put(n.data.replace(/\s+/g, " "));
    if (n.nodeType !== 1) return;
    const tag = n.tagName.toUpperCase();
    if (tag === "IMG" || tag === "CANVAS" || tag === "SVG") return picture(n);
    if (SKIP.has(tag) || n.getAttribute("aria-hidden") === "true") return;
    if (/^H[1-6]$/.test(tag)) { heading = flat(n.textContent).replace(/^#+\s*/, ""); lead = ""; put("\n\n" + "#".repeat(+tag[1]) + " " + heading + "\n"); n.querySelectorAll("img").forEach(picture); return; }
    if (tag === "PRE") return code(n);
    if (tag === "TABLE") return table(n);
    if (tag === "CODE") return put("`" + flat(n.textContent) + "`");
    if (tag === "BR") return put("\n");
    if (tag === "A" && n.href && /^https?:/.test(n.href)) links.push({ url: n.href.split("#")[0], text: flat(n.textContent).slice(0, 120), heading });
    if (n.getAttribute("role") === "tablist") return;
    if (n.getAttribute("role") === "tabpanel") { const l = document.getElementById(n.getAttribute("aria-labelledby") || "?"); if (l) put("\n" + flat(l.textContent) + ":\n"); }
    const block = BLOCK.has(tag);
    if (block) put(tag === "LI" ? "\n- " : "\n");
    n.childNodes.forEach(walk);
    if (block) { put("\n"); const t = flat(n.textContent); if (tag === "P" && t) lead = t; }
  };
  walk(root);
  let text = "", fence = false;
  for (const line of out.join("").split("\n")) { if (line.trim().startsWith("```")) fence = !fence; text += (fence ? line : line.replace(/[ \t]+/g, " ").trim()) + "\n"; }
  text = text.replace(/- \n+(?=\S)/g, "- ").replace(/\n{3,}/g, "\n\n").trim();
  let base = "";                                    // Hugging Face's "Model tree": the model this one was made from
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t; !base && (t = texts.nextNode());) {
    if (!/^base models?:?$/i.test(flat(t.data)) || root.contains(t)) continue;
    for (let up = t.parentElement, n = 0; up && n < 4 && !base; up = up.parentElement, n++) for (const a of up.querySelectorAll("a[href]"))
      if (a.host === location.host && /^\/[\w.-]+\/[\w.-]+$/.test(a.pathname) && a.pathname !== location.pathname) { base = a.pathname.slice(1); break; }
  }
  return { url: location.href, base, title: document.title, text: text.slice(0, 400000), pictures: pictures.slice(0, 40), links: links.slice(0, 400), whole: root === document.body };
})()"""
