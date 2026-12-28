// A list to choose from where every line shows what it is, as in Word: a font name in its own font, a size as a sample at that size (Settings > Appearance; the user, 12-27: "the dropdown does not show how the fonts look"). Not dropdown.js: that one has only plain words and no line to type in.
import { h } from "./api.js";

let shut = null;

/** shown() -> {text, style}: what stands on the button. items() -> [{value, text, style, note}]. onPick(value). typed: {hint, take(text) -> value or null}. more() -> {text, run} or null: a button at the bottom that may fill the list.
 *  The button gets .fresh(): write it anew after something else has changed. */
export function pick({ label, shown, items, value, onPick, typed, more, opened }) {
  const face = h("span", { class: "pick-face" });
  const button = h("button", { type: "button", class: "pick-btn", "aria-haspopup": "listbox", "aria-expanded": "false",
    onclick: (e) => { e.preventDefault(); const mine = button.dataset.open; shut?.(); if (!mine) open(); }, onkeydown: (e) => { if (["ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); if (!button.dataset.open) open(); } } }, face);
  button.fresh = () => { const s = shown(); face.textContent = s.text; face.style.cssText = s.style || ""; button.setAttribute("aria-label", `${label}: ${s.text}`); };
  button.fresh();

  function open() {
    let at = -1, lines = [];
    const list = h("div", { class: "pick-list", role: "listbox", "aria-label": label, tabindex: "0" }), foot = h("div", { class: "pick-foot" });
    const field = h("input", { type: "text", placeholder: typed.hint, "aria-label": `${label}: ${typed.hint}`, oninput: () => fill(), onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); const v = typed.take(field.value.trim(), lines.map((l) => l.item)); if (v != null) choose(v); } } });
    const box = h("div", { class: "pick-box", role: "dialog", "aria-label": label }, field, list, foot);
    const choose = (v) => { onPick(v); shut(true); };
    const mark = (i, near) => { if (!lines.length) return; lines[at]?.el.classList.remove("at"); at = Math.min(lines.length - 1, Math.max(0, i)); const el = lines[at].el; el.classList.add("at"); list.setAttribute("aria-activedescendant", el.id); el.scrollIntoView({ block: near || "nearest" }); };
    function fill() {
      const want = typed.filter ? field.value.trim().toLowerCase() : "";
      lines = items().filter((x) => !want || x.text.toLowerCase().includes(want)).map((item, i) => ({ item, el: h("div", { class: "pick-item" + (item.value === value() ? " chosen" : ""), role: "option", id: `pick-${i}`, "aria-selected": String(item.value === value()), onclick: () => choose(item.value) }, h("span", { style: item.style }, item.text), item.note && h("small", {}, item.note)) }));
      list.replaceChildren(...(lines.length ? lines.map((l) => l.el) : [h("div", { class: "muted pick-item" }, "Nothing with this name. Enter takes it as you typed it.")]));
      at = -1; mark(Math.max(0, lines.findIndex((l) => l.item.value === value())), "center");
      const m = more?.();
      foot.replaceChildren(...(m ? [h("button", { type: "button", class: "btn small", onclick: async (e) => { e.target.disabled = true; try { await m.run(); if (box.isConnected) { fill(); place(); list.focus(); } } catch { foot.replaceChildren(h("span", { class: "muted small" }, "The browser did not give the list. Type the name at the top.")); } } }, m.text)] : []));
    }
    let word = "", since = 0;
    list.addEventListener("keydown", (e) => {
      const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8, Home: -1e6, End: 1e6 }[e.key];
      if (step) { e.preventDefault(); mark(at + step); }
      else if (e.key === "Enter" || (e.key === " " && Date.now() - since > 800)) { e.preventDefault(); if (lines[at]) choose(lines[at].item.value); }
      else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); word = Date.now() - since > 800 ? e.key : word + e.key; since = Date.now(); const i = lines.findIndex((l) => l.item.text.toLowerCase().startsWith(word.toLowerCase())); if (i >= 0) mark(i); }
    });
    field.addEventListener("keydown", (e) => { if (e.key === "ArrowDown") { e.preventDefault(); list.focus(); } });
    /** Below the button, or above it when there is more room; never out of the window. */
    function place() {
      const zoom = Number(getComputedStyle(document.body).zoom) || 1, r = button.getBoundingClientRect(), W = innerWidth / zoom, H = innerHeight / zoom, top = r.top / zoom, bottom = r.bottom / zoom, up = H - bottom < 260 && top > H - bottom;
      box.style.maxHeight = `${Math.max(120, Math.min(420, (up ? top : H - bottom) - 14))}px`;
      box.style.left = `${Math.max(8, Math.min(r.right / zoom - box.offsetWidth, W - box.offsetWidth - 8))}px`;
      box.style.top = up ? "auto" : `${bottom + 5}px`; box.style.bottom = up ? `${H - top + 5}px` : "auto";
    }
    const out = (e) => { if (!box.contains(e.target) && !button.contains(e.target)) shut(); };
    const esc = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); shut(true); } };
    const left = (e) => { if (e.relatedTarget && !box.contains(e.relatedTarget) && e.relatedTarget !== button) shut?.(); };
    const moved = (e) => { if (e.type === "scroll" && box.contains(e.target)) return; const r = button.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight || !button.isConnected) shut(); else place(); };   // the page moves: the list goes with its button
    shut = (back) => { shut = null; for (const [n, f] of [["mousedown", out], ["keydown", esc], ["scroll", moved]]) document.removeEventListener(n, f, true); removeEventListener("resize", moved); box.removeEventListener("focusout", left); box.remove(); delete button.dataset.open; button.setAttribute("aria-expanded", "false"); if (back) button.focus({ preventScroll: true }); };
    document.body.append(box); button.dataset.open = "1"; button.setAttribute("aria-expanded", "true");
    fill(); place(); mark(at, "center"); list.focus({ preventScroll: true });
    for (const [n, f] of [["mousedown", out], ["keydown", esc], ["scroll", moved]]) document.addEventListener(n, f, true);
    addEventListener("resize", moved); box.addEventListener("focusout", left);
    opened?.().then((changed) => { if (changed && box.isConnected && !field.value) { fill(); place(); } }).catch(() => {});
  }
  return button;
}
