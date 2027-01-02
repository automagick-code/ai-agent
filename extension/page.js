// What runs inside a page, in a world of its own that the page's scripts can not reach: reading, numbering, pressing, filling. Put there by worker.js, only on websites he said yes to.
// A frame in it is read by itself, only its words (own.plain, sight.js). What stands in a password or card box never leaves this file: read() and describe() say only filled or empty.
(() => {
if (globalThis.__own) return true;
const els = [], was = new WeakSet(), own = globalThis.__own = { dirty: false };
const PASS = /passw|passwd|\bpwd|passcode|passphrase|kennwort|contrase|mot.?de.?passe|wachtwoord|senha/i, CARD = /^cc-|card.?(?:num|no\b)|cardnumber|\bcvc|\bcvv|security.?code|\biban\b/i;
const flat = (t) => String(t || "").replace(/\s+/g, " ").trim();
const hints = (el) => [el.name, el.id, el.autocomplete, el.getAttribute("autocomplete")].join(" ");
const dots = (el) => { try { const v = getComputedStyle(el).webkitTextSecurity; return !!v && v !== "none"; } catch { return false; } };
const secret = (el) => (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) && (el.type === "password" || was.has(el) || PASS.test(hints(el)) || dots(el));
const card = (el) => el instanceof HTMLInputElement && (CARD.test(el.autocomplete || "") || CARD.test(hints(el)));
const remember = (root) => { for (const el of root.querySelectorAll?.("input[type=password i]") || []) was.add(el); };
new MutationObserver((rows) => { for (const r of rows) { if (r.type === "attributes") { if (/^password$/i.test(r.oldValue || "") || r.target.type === "password") was.add(r.target); }
  else for (const n of r.addedNodes) { if (n.type === "password") was.add(n); remember(n); } } }).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ["type"], attributeOldValue: true });
remember(document);
document.addEventListener("input", (e) => { if (e.isTrusted && !looks(e.target)) own.dirty = true; }, true);          // typed by hand or keyboard
const seen = (el) => { if (el.checkVisibility && !el.checkVisibility({ checkVisibilityCSS: true, checkOpacity: false })) return false; const r = el.getBoundingClientRect(); return getComputedStyle(el).display === "contents" || r.width > 0 && r.height > 0 || el.children.length > 0 || el.childNodes.length > 0 && r.height > 0; };
const BUTTONS = new Set(["button", "submit", "reset", "image"]);
const kind = (el) => {
  const tag = el.localName, role = (el.getAttribute("role") || "").toLowerCase();
  if (tag === "input") { const t = el.type; return BUTTONS.has(t) ? "button" : t === "hidden" ? "" : t === "checkbox" || t === "radio" ? t : t === "file" ? "file box" : t === "range" ? "slider" : secret(el) ? "password box" : "textbox"; }
  if (tag === "textarea") return "textbox"; if (tag === "select") return "list";
  if (tag === "button" || tag === "summary") return role === "tab" ? "tab" : role === "checkbox" || role === "switch" ? role : "button";
  if (tag === "a" && el.hasAttribute("href")) return role === "button" ? "button" : "link";
  if (el.isContentEditable && !el.parentElement?.isContentEditable) return "textbox";
  if (["button", "checkbox", "radio", "tab", "switch", "option"].includes(role)) return role; if (role.startsWith("menuitem")) return "button"; if (role === "link") return "button";
  if (tag === "a" && el.onclick || el.hasAttribute("onclick")) return "button";
  return "";
};
const words = (el) => { let out = ""; const go = (n) => { if (n.nodeType === 3) out += n.data; else if (n.nodeType === 1) { if (["script", "style", "template", "noscript"].includes(n.localName) || kindOfField(n)) return; if (n.localName === "img") out += " " + (n.alt || ""); out += getComputedStyle(n).display.startsWith("inline") ? "" : " "; for (const c of (n.shadowRoot || n).childNodes) go(c); } }; for (const c of (el.shadowRoot || el).childNodes) go(c); return flat(out); };
const kindOfField = (n) => n.localName === "input" || n.localName === "textarea" || n.localName === "select";
const name = (el) => {
  const by = flat((el.getAttribute("aria-labelledby") || "").split(/\s+/).map((id) => id && el.getRootNode().getElementById?.(id)).filter(Boolean).map(words).join(" "));
  const field = kindOfField(el) && !BUTTONS.has(el.type);
  const label = field || el.labels ? flat([...(el.labels || [])].map(words).join(" ")) : "";
  const inside = field || el.isContentEditable ? "" : BUTTONS.has(el.type) && el.localName === "input" ? flat(el.value || el.alt || (el.type === "submit" ? "Submit" : "")) : words(el);
  const said = flat(el.getAttribute("aria-label"));
  // what is to be seen counts: a hidden name that says something else stands beside it
  const all = [inside, by, said, label].filter(Boolean).filter((x, i, a) => a.findIndex((y) => y.toLowerCase().includes(x.toLowerCase())) === i || a.indexOf(x) === i && !a.some((y, j) => j < i && y.toLowerCase().includes(x.toLowerCase())));
  return (all.join(" / ") || flat(el.title || el.placeholder || el.getAttribute("aria-placeholder") || (field ? el.name : ""))).slice(0, 300);
};
/** What a button without words is called in the page's code: id, class, picture, drawing. His word 12-28 21:49: "looking at the HTML source". */
const BUTTONLIKE = new Set(["button", "link", "tab"]);
const EMPTY = /^(?:btn|button|icons?|svg|css|img|image|wrapper|container|inner|outer|root|the|and|div|span|link|item|small|large|medium|primary|secondary|round|rounded|flex|hidden|active|default|base|https?|www|com|png|jpg|webp|static|assets|sprite|none|text|sr|only|mui|chakra|ant|fas|far|fab)$/;
const code = (el) => {
  const out = [], put = (t) => { for (const w of String(t || "").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase().split(/[^a-z]+/)) if (w.length > 2 && !EMPTY.test(w) && !out.includes(w)) out.push(w); };
  for (const n of [el, ...[...el.querySelectorAll("*")].slice(0, 12)]) {
    for (const a of ["data-testid", "data-test", "data-action", "data-icon", "name", "id", "title"]) put(n.getAttribute(a));
    if (n.localName === "title") put(n.textContent); if (n.localName === "use") put((n.getAttribute("href") || n.getAttribute("xlink:href") || "").split("#").pop());
    if (n.localName === "img") put((n.getAttribute("src") || "").startsWith("data:") ? "" : (n.getAttribute("src") || "").split(/[?#]/)[0].split("/").pop());
    put((n.getAttribute("class") || "").split(/\s+/).filter((c) => !/[:[\d]/.test(c)).join(" ")); put((n.getAttribute("onclick") || "").slice(0, 60));
  }
  return out.slice(0, 8).join(" ");
};
const auto = (el) => { try { return el.matches(":autofill"); } catch { return false; } };          // the browser put its kept login there; the page itself sees it only after a real press
const full = (el) => Boolean(el.value) || auto(el);
const value = (el) => secret(el) || card(el) ? (full(el) ? "filled, not shown" : "empty") : !el.value && auto(el) ? "filled in by the browser" : el.localName === "select" ? flat([...el.selectedOptions].map((o) => o.text).join(", ")) : el.isContentEditable ? words(el) : String(el.value ?? "");
const near = (el) => { let box = el.closest("form,[role=dialog],dialog") || el; if (box === el || words(box).length < 40) for (let i = 0; i < 4 && box.parentElement && words(box).length < 400; i++) box = box.parentElement; return words(box).slice(0, 6000); };
const fields = (el) => { const root = el.form || el.closest("form,[role=dialog],dialog") || document; return [...root.querySelectorAll("input,textarea,select,[contenteditable]")].filter((f) => ["textbox", "password box", "list", "checkbox", "radio"].includes(kind(f)) && seen(f)); };
own.describe = (n) => {
  const el = els[n - 1]; if (!el || !el.isConnected) return null;
  const k = kind(el) || "button", form = el.form || (el.localName !== "a" ? el.closest("form") : null), all = fields(el);
  const d = { kind: k, name: name(el), href: el.localName === "a" ? el.href : "", type: el.type || "", off: !!el.disabled || el.getAttribute("aria-disabled") === "true", seen: seen(el), checked: !!el.checked || el.getAttribute("aria-checked") === "true",
    submits: !!form && (el.type === "submit" || el.type === "image"), method: form ? (el.getAttribute("formmethod") || form.getAttribute("method") || "get").toLowerCase() : "", action: form ? String(el.getAttribute("formaction") || form.getAttribute("action") || "") : "",
    secrets: all.filter((f) => secret(f)).length, login: all.some((f) => secret(f) && full(f)), card: all.some(card), dirty: own.dirty, around: near(el), own_card: card(el), most: el.maxLength > 0 ? el.maxLength : 0, box: el.localName === "input" && el.type === "password",
    fields: all.filter((f) => f.type !== "radio" || f.checked).slice(0, 40).map((f) => [name(f).slice(0, 80), f.type === "checkbox" || f.type === "radio" ? (f.checked ? "ticked" : "not ticked") : value(f).slice(0, 2000)]) };
  d.code = /[a-z]/i.test(d.name) ? "" : code(el);
  d.here = d.href && d.href.split("#")[0] === location.href.split("#")[0] && d.href.includes("#");
  if (["textbox", "password box", "list"].includes(k)) d.around = "";
  d.key = JSON.stringify([d.kind, d.name, d.href, d.type, d.method, d.action, d.submits, d.secrets, d.card, d.fields]);
  return d;
};
own.human = () => {
  if (document.querySelector("[name=g-recaptcha-response],[name=h-captcha-response],[name=cf-turnstile-response]") && [...document.querySelectorAll("[name=g-recaptcha-response],[name=h-captcha-response],[name=cf-turnstile-response]")].every((x) => (x.value || "").length > 15)) return "";
  const big = (el) => { const r = el.getBoundingClientRect(); return seen(el) && r.width >= 60 && r.height >= 30 && !el.closest(".grecaptcha-badge") && getComputedStyle(el).opacity !== "0"; };
  for (const f of document.querySelectorAll("iframe")) if (/recaptcha|hcaptcha|challenges\.cloudflare|arkoselabs|funcaptcha|geetest|captcha/i.test(f.src + " " + f.title) && !/size=invisible/.test(f.src) && big(f)) return "a frame that checks for humans";
  for (const f of document.querySelectorAll(".cf-turnstile,[id*=captcha i],[class*=captcha i],[name*=captcha i],[data-sitekey]")) if (big(f) && !(f.localName === "input" && f.value) && f.getAttribute("data-size") !== "invisible" && (f.matches("input,.cf-turnstile,[data-sitekey]") || f.querySelector("input:not([type=hidden]),canvas,img,button,iframe,[role=slider]"))) return "a check for humans";
  return "";
};
let plain = false;
own.plain = () => { if (innerWidth < 200 || innerHeight < 80 || own.human()) return ""; plain = true; try { return own.read().text.slice(0, 8000); } finally { plain = false; } };
own.read = () => {
  els.length = 0; let out = "";
  const line = () => { if (out && !out.endsWith("\n")) out += "\n"; }, add = (t) => { if (/^\s/.test(t) && !/\s$/.test(out)) out += " "; const f = flat(t); if (f) out += f + (/\s$/.test(t) ? " " : ""); };
  const go = (n) => {
    if (n.nodeType === 3) return add(n.data);
    if (n.nodeType !== 1 || ["script", "style", "noscript", "template", "head", "svg", "canvas", "object", "embed"].includes(n.localName) || !seen(n)) return;
    if (n.localName === "iframe") { let h = ""; try { h = new URL(n.src).hostname; } catch {} if (h) { line(); out += `(a frame of ${h}, not read)\n`; } return; }
    if (n.localName === "br") return line();
    const k = kind(n);
    if (k) {
      els.push(n); if (n.type === "password") was.add(n);
      const v = value(n), more = k === "textbox" || k === "password box" || k === "list" || k === "slider" ? (v ? ` = ${k === "password box" || card(n) ? v : JSON.stringify(flat(v).slice(0, 300))}` : " (empty)") + (n.required ? " needed" : "") : ["checkbox", "radio", "switch"].includes(k) ? (n.checked || n.getAttribute("aria-checked") === "true" ? " (ticked)" : " (not ticked)") : "";
      const pick = k === "list" ? ` choices: ${[...n.options].slice(0, 40).map((o) => flat(o.text)).join(" | ")}` : "";
      if (out && !/\s$/.test(out)) out += " ";
      out += `[${plain ? "" : els.length + " "}${k} ${JSON.stringify(name(n).slice(0, 160))}${/\p{L}/u.test(name(n)) || !BUTTONLIKE.has(k) ? "" : ((c) => c && ` in the code: ${c}`)(code(n))}${more}${pick}${n.disabled ? " (grey)" : ""}] `;
      return;
    }
    if (n.localName === "img") { if (n.alt) add(` (picture: ${n.alt}) `); return; }
    if (n.localName === "label" && n.control && seen(n.control) && !n.contains(n.control)) return;        // its words stand at the field
    const block = !/^(inline|contents)/.test(getComputedStyle(n).display), h = /^h[1-6]$/.test(n.localName);
    if (block) line(); if (h) out += "# ";
    const kids = n.localName === "slot" && n.assignedNodes().length ? n.assignedNodes() : (n.shadowRoot || n).childNodes;
    for (const c of kids) go(c);
    if (n.localName === "td" || n.localName === "th") out += " | "; else if (block) line();
  };
  if (document.body) go(document.body);
  return { url: location.href, title: document.title, text: out.replace(/[ \t]+\n/g, "\n").replace(/\n{2,}/g, "\n").trim(), boxes: els.filter((e) => secret(e)).length, human: own.human(), state: document.readyState };
};
own.box = (n) => { const el = els[n - 1]; if (!el?.isConnected) return null; el.scrollIntoView({ block: "nearest", behavior: "instant" }); const r = el.getBoundingClientRect(), old = el.style.outline; el.style.outline = "3px solid #e5534b"; setTimeout(() => { el.style.outline = old; }, 700); return r.width > 2 && r.height > 2 && r.width < 400 && r.height < 300 ? { x: Math.max(0, r.x - 90 + scrollX), y: Math.max(0, r.y - 24 + scrollY), width: r.width + 180, height: r.height + 48 } : null; };
/** For his eyes only: a pointer that goes to the button, and a frame around it. In a shadow of its own, so the page's own look and scripts do not meet it; nothing can be pressed on it. */
let showing = null, from = [40, 40];
own.point = (n) => {
  const el = els[n - 1]; if (!el?.isConnected) return false;
  el.scrollIntoView({ block: "center", behavior: "instant" });
  const r = el.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2; showing?.remove();
  const box = showing = document.createElement("symphony-pointer"), in_ = box.attachShadow({ mode: "closed" }), frame = document.createElement("div"), hand = document.createElement("div");
  box.style.cssText = "all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647";
  frame.style.cssText = `position:fixed;left:${r.x - 4}px;top:${r.y - 4}px;width:${r.width + 8}px;height:${r.height + 8}px;box-sizing:border-box;border:3px solid #34d399;border-radius:8px;opacity:0;transition:opacity .25s .25s`;
  hand.style.cssText = `position:fixed;left:0;top:0;width:18px;height:18px;border-radius:50%;background:#34d399;border:2px solid #06281c;box-shadow:0 1px 6px #0008;transform:translate(${from[0] - 9}px,${from[1] - 9}px);transition:transform .35s ease-out`;
  in_.append(frame, hand); document.documentElement.append(box); void hand.offsetWidth;
  hand.style.transform = `translate(${x - 9}px,${y - 9}px)`; frame.style.opacity = "1"; from = [x, y];
  setTimeout(() => { box.remove(); if (showing === box) showing = null; }, 1500); return true;
};
own.click = (n, key, sent) => {
  const el = els[n - 1], d = own.describe(n); if (!d) return "gone"; if (key !== d.key) return "changed"; if (d.off) return "grey"; if (!d.seen) return "hidden";
  if (el.localName === "a") el.target = "_self"; if (el.form) { el.form.setAttribute("target", "_self"); el.removeAttribute("formtarget"); }
  el.scrollIntoView({ block: "center" }); const s = spot(el), at = { bubbles: true, cancelable: true, composed: true, clientX: s.x, clientY: s.y, button: 0, view: window };
  if (sent) own.dirty = false;
  for (const [T, t] of [[PointerEvent, "pointerdown"], [MouseEvent, "mousedown"], [PointerEvent, "pointerup"], [MouseEvent, "mouseup"]]) el.dispatchEvent(new T(t, at));
  if (el.isConnected) el.click(); return "ok";
};
const put = (el, text) => { const P = el.localName === "textarea" ? HTMLTextAreaElement : HTMLInputElement; Object.getOwnPropertyDescriptor(P.prototype, "value").set.call(el, text); el.dispatchEvent(new InputEvent("input", { bubbles: true, composed: true, inputType: "insertText" })); el.dispatchEvent(new Event("change", { bubbles: true })); };
own.fill = (n, text) => {
  const el = els[n - 1], d = own.describe(n); if (!d) return ["gone"]; if (d.off || el.readOnly) return ["grey"]; if (!d.seen) return ["hidden"];
  if (secret(el)) return ["secret"]; if (card(el)) return ["card"]; if (!["textbox", "list", "slider"].includes(d.kind)) return ["kind", d.kind];
  own.dirty ||= !looks(el); el.focus();
  if (d.kind === "list") { const w = flat(text).toLowerCase(), o = [...el.options].find((x) => flat(x.text).toLowerCase() === w) || [...el.options].find((x) => x.value.toLowerCase() === w); if (!o) return ["choice"]; el.value = o.value; el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); }
  else if (el.isContentEditable) { getSelection().selectAllChildren(el); document.execCommand(text ? "insertText" : "delete", false, text); }
  else put(el, el.localName === "input" ? text.replace(/[\r\n]+/g, " ") : text);
  return ["ok", secret(el) ? "" : value(el), globalThis.__field(el, d.name)];
};
/** Typing letter by letter (worker.js, type): the same refusals as fill; what stands in the box is marked, so the first letter replaces it. "plain" = this kind is filled at once. */
own.begin = (n) => {
  const el = els[n - 1], d = own.describe(n); if (!d) return "gone"; if (d.off || el.readOnly) return "grey"; if (!d.seen) return "hidden"; if (secret(el)) return "secret"; if (card(el)) return "card";
  if (d.kind !== "textbox" || el.localName === "input" && !/^(text|search|email|tel|url|)$/.test(el.type)) return "plain";
  own.dirty ||= !looks(el); el.scrollIntoView({ block: "center", behavior: "instant" }); el.focus(); if (el.isContentEditable) getSelection().selectAllChildren(el); else el.select(); return own.typing(n) ? "ok" : "plain";
};
own.typing = (n) => { const el = els[n - 1], a = active(); return Boolean(el) && (a === el || el.isContentEditable && el.contains(a)) && !secret(el) && !card(el); };
own.typed = (n) => { const el = els[n - 1], d = own.describe(n); return d ? ["ok", value(el), globalThis.__field(el, d.name)] : ["gone"]; };
const ready = (n, key) => { const d = own.describe(n); return !d ? "gone" : key !== d.key ? "changed" : d.off ? "grey" : !d.seen ? "hidden" : "ok"; };
const alone = (el) => { if (el.localName === "a") el.target = "_self"; if (el.form) { el.form.setAttribute("target", "_self"); el.removeAttribute("formtarget"); } };       // no second window
const spot = (el, dx = 0, dy = 0) => { const p = picked.get(el), r = !p && el.getClientRects()[0] || el.getBoundingClientRect(), x = p ? r.x + r.width * p[0] : r.x + r.width / 2 + dx, y = p ? r.y + r.height * p[1] : r.y + r.height / 2 + dy; let top = document.elementFromPoint(x, y); while (top?.shadowRoot) { const in_ = top.shadowRoot.elementFromPoint(x, y); if (!in_ || in_ === top) break; top = in_; } return { x, y, w: r.width, h: r.height, free: Boolean(top) && (top === el || el.contains(top) || top.control === el) }; };
own.aim = (n, key, dx, dy) => { const how = ready(n, key); if (how !== "ok") return { how }; const el = els[n - 1]; alone(el); el.scrollIntoView({ block: "center", behavior: "instant" }); return { how, ...spot(el, dx, dy) }; };
own.still = (n, key, dx, dy) => ready(n, key) === "ok" && spot(els[n - 1], dx, dy).free;
own.size = () => [document.readyState, document.body ? document.body.textContent.length : 0, location.href];
/** Is it still coming in? "loading": a sign of it is to be seen; "thin": hardly any words, and the page has scripts. */
own.late = () => {
  const inView = (el) => { const r = el.getBoundingClientRect(); return seen(el) && r.width > 8 && r.height > 8 && r.top < innerHeight && r.bottom > 0 && getComputedStyle(el).visibility !== "hidden"; };
  if ([...document.querySelectorAll("[aria-busy=true],[role=progressbar],[class*=skeleton i],[class*=spinner i],[class*=shimmer i],[class~=loading i],[class~=loader i]")].slice(0, 60).some(inView)) return "loading";
  return document.scripts.length && (document.body?.innerText || "").trim().length < 200 ? "thin" : "";
};
/** The data that stands in the page itself, for its own scripts. */
own.data = () => { let all = 0; return [...document.querySelectorAll('script[type="application/json"],script[type="application/ld+json"]')].map((s) => [s.id || (s.type.includes("ld") ? "about the page" : "data"), s.textContent.trim()]).filter(([, t]) => t.length > 40 && (all += t.length) < 2e6).slice(0, 20); };
// ---------- by sight ----------
const picked = new WeakMap();                                              // something without a name that was pointed at: where on it
/** What can be pressed, is to be seen now and is not covered. */
own.marks = () => { own.read(); return els.map((el, i) => [el, i + 1]).filter(([el]) => el.isConnected && seen(el)).map(([el, n]) => { const s = spot(el), r = el.getBoundingClientRect(); return { n, kind: kind(el), name: name(el).slice(0, 60), rect: [r.x, r.y, r.width, r.height], ok: s.free && s.x >= 0 && s.y >= 0 && s.x < innerWidth && s.y < innerHeight && r.width > 3 && r.height > 3 }; }).filter((m) => m.ok).slice(0, 90); };
/** x and y in thousandths of the picture -> the number of what is there. Something the page gives no name to (a drawing, a map) counts as it is, at just that spot. */
own.pick = (px, py) => {
  const x = px / 1000 * innerWidth, y = py / 1000 * innerHeight, d = own.at(x, y); if (d === "frame") return "frame";
  if (d) return under.n;
  const el = deep(x, y); if (!el || el === document.body || el === document.documentElement) return 0;
  const r = el.getBoundingClientRect(); picked.set(el, [(x - r.x) / r.width, (y - r.y) / r.height]);
  const i = els.indexOf(el); return i < 0 ? els.push(el) : i + 1;
};
/** The page, or the part of it that moves. */
const mover = () => { const page = document.scrollingElement; if (page && page.scrollHeight > innerHeight + 20) return page; return [...document.querySelectorAll("*")].filter((el) => el.scrollHeight > el.clientHeight + 40 && el.clientHeight > innerHeight * .4 && /auto|scroll/.test(getComputedStyle(el).overflowY)).sort((a, b) => b.clientHeight * b.clientWidth - a.clientHeight * a.clientWidth)[0] || page; };
own.scroll = (screens) => { const m = mover(); m?.scrollBy({ top: screens * Math.min(m.clientHeight, innerHeight) * .85, behavior: "instant" }); return true; };
own.where = () => { const m = mover(); return m ? [Math.round(m.scrollTop), Math.min(m.clientHeight, innerHeight), m.scrollHeight] : [0, innerHeight, innerHeight]; };
/** The page as it stands there now, for the app to find the offers in it (core/offers_page.py). What was typed in is not in it. */
own.html = () => { const add = (r) => [...r.querySelectorAll("*")].filter((e) => e.shadowRoot).map((e) => `<div>${e.shadowRoot.innerHTML}${add(e.shadowRoot)}</div>`).join(""); return ((document.body ? document.body.outerHTML : "") + add(document)).slice(0, 3000000); };
own.wall = () => ({ human: own.human(), text: document.body ? document.body.innerText.slice(0, 1600) : "" });
// ---------- for mouse and keyboard (core/his_hands.py): what is under the mouse, what has the keyboard, where things are ----------
const under = { n: 0 }, at = (el) => { let n = els.indexOf(el); if (n < 0) n = els.push(el) - 1; under.n = n + 1; return own.describe(n + 1); };
const deep = (x, y) => { let el = document.elementFromPoint(x, y); while (el?.shadowRoot) { const in_ = el.shadowRoot.elementFromPoint(x, y); if (!in_ || in_ === el) break; el = in_; } return el; };
own.at = (x, y) => {
  const el = deep(x, y);
  if (!el) return null; if (el.localName === "iframe" || el.localName === "object" || el.localName === "embed") return "frame";
  const hand = getComputedStyle(el).cursor === "pointer"; let up = el, top = el;
  for (; up; up = up.parentElement || up.getRootNode().host) { if (up.localName === "label" && up.control) { up = up.control; break; } if (kind(up)) break; if (hand && getComputedStyle(up).cursor === "pointer") top = up; }
  const it = up || (hand ? top : null); if (!it) return null;
  if (it.localName === "a") it.target = "_self"; if (it.form) { it.form.setAttribute("target", "_self"); it.removeAttribute("formtarget"); }
  return at(it);
};
/** A search box or a filter ("price up to 1,000", sorting): nothing of his is sent off with it. Not in a form that also asks for a message, an address or a password. */
const LOOKS = /search|find|look ?up|filter|keyword|sort|\bmin|\bmax|price|preis|budget|zip|postal|plz|qty|quantity|such|recherch|buscar|cerca|zoek/i;
const looks = (el) => { if (!el?.getAttribute) return false; const f = el.form || el.closest("form"); if (el.localName === "textarea" || el.isContentEditable || f && [...f.elements].some((x) => x.localName === "textarea" || /^(password|email|tel|file)$/.test(x.type))) return false;
  return el.localName === "select" || ["search", "range"].includes(el.type) || /searchbox/i.test(el.getAttribute("role") || "") || LOOKS.test([el.name, el.id, el.placeholder, el.getAttribute("aria-label"), el.labels?.[0]?.textContent].filter(Boolean).join(" ")); };
const active = () => { let el = document.activeElement; while (el?.shadowRoot?.activeElement) el = el.shadowRoot.activeElement; return el; };
own.focused = () => { if (!document.hasFocus()) return "outside"; const el = active(); return !el || el === document.body || el === document.documentElement ? null : el.localName === "iframe" ? "frame" : at(el); };
own.enter = () => {
  const el = active(); if (!el || el.localName !== "input") return "sends"; const search = el.type === "search" || /search/i.test(el.getAttribute("role") || "");
  if (!el.form) return search || !own.dirty ? null : "sends";
  const first = [...el.form.elements].find((b) => b.type === "submit" || b.type === "image"); if (first) return at(first);
  return search || (el.form.getAttribute("method") || "get").toLowerCase() === "get" && !fields(el).some(secret) ? null : "sends";
};
own.places = () => els.filter((el) => el.isConnected && seen(el)).map((el) => { const r = el.getBoundingClientRect(), k = kind(el); return { kind: k, name: name(el).slice(0, 160), value: ["textbox", "list", "slider", "password box"].includes(k) ? value(el) : "", on: !el.disabled, focus: el === active(), rect: [r.x, r.y, r.width, r.height] }; })
  .filter((c) => c.rect[2] > 0 && c.rect[3] > 0 && c.rect[0] >= 0 && c.rect[1] >= 0 && c.rect[0] + c.rect[2] <= innerWidth + 1 && c.rect[1] + c.rect[3] / 2 <= innerHeight);
own.bare = () => ![...document.querySelectorAll("input,textarea")].some((el) => secret(el) && el.value && el.type !== "password" && !dots(el));
own.inner = () => [innerWidth, innerHeight];
/** d: what -> his value, or a list of them: then he has to be asked which one. */
own.details = (n, d) => {
  const el = els[n - 1], done = [], open = []; if (!el) return { done, open };
  for (const f of fields(el)) {
    const k = kind(f); if (!["textbox", "list"].includes(k) || secret(f) || card(f) || f.disabled || f.readOnly || k === "textbox" && value(f)) continue;
    const what = globalThis.__field(f, name(f)), i = els.indexOf(f) + 1 || els.push(f); if (!what) continue;
    if (!d[what]) { open.push([i, name(f) || f.name, []]); continue; }
    if (Array.isArray(d[what])) { open.push([i, name(f) || f.name, d[what]]); continue; }
    const got = own.fill(i, d[what]); if (got[0] === "ok") done.push([name(f) || f.name, got[1]]);
  }
  return { done, open };
};
/** The empty password boxes of the form that box n stands in (all: also the filled ones). Only real ones. */
own.passes = (n) => { const el = els[n - 1]; if (!el || !el.isConnected) return []; return fields(el).filter((f) => f.type === "password" && !f.disabled && !f.readOnly && !card(f)).map((f) => [els.indexOf(f) + 1 || els.push(f), f.maxLength > 0 ? f.maxLength : 0]); };
/** Puts the cursor into a password box; the letters come from the browser, as if typed (worker.js). */
own.ready = (n) => { const el = els[n - 1]; if (!el || !el.isConnected) return "gone"; if (el.type !== "password" || !seen(el)) return "kind"; el.scrollIntoView({ block: "center", behavior: "instant" }); el.focus(); el.select(); own.dirty = true; return document.activeElement === el || active() === el ? "ok" : "hidden"; };
own.putSecret = (n, text) => { const el = els[n - 1]; if (own.ready(n) !== "ok") return "hidden"; put(el, text); return el.value === text ? "ok" : "hidden"; };
own.tools = { els, seen, kind, name, words, code };                       // for parts.js
own.holds = (n) => els[n - 1]?.value.length || 0;
return true;
})();
