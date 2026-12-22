// Pieces page: a text field where {what} is shown as a chip "the subject". It answers to value, selectionStart and setSelectionRange like a normal field.
import { h } from "./api.js";
import { blankName, parts } from "./pieces_logic.js";

const TITLE = { what: "What you type each time you start it. Backspace takes it out.", item: "The part that is worked on now. Backspace takes it out." };
const chip = (blank) => h("span", { class: "pz-sub", contenteditable: "false", "data-blank": blank, title: TITLE[blank] || "Handed over when it starts" }, blankName(blank));
const read = (node) => (node.nodeType === 3 ? node.data : node.dataset?.blank ? `{${node.dataset.blank}}` : node.tagName === "BR" ? "" : [...node.childNodes].map(read).join(""));

export function textField(key, value, { label, placeholder, onInput }) {
  const el = h("div", { class: "pz-text", contenteditable: "plaintext-only", role: "textbox", "aria-label": label, "aria-placeholder": placeholder, "data-placeholder": placeholder, "data-k": key, spellcheck: "false" });
  const put = (v) => el.replaceChildren(...parts(v).map((p) => (p.blank ? chip(p.blank) : document.createTextNode(p))));
  const at = (end) => {                               // how many characters stand before the cursor
    const sel = getSelection();
    if (!sel.rangeCount || !el.contains(sel.anchorNode)) return null;
    const r = sel.getRangeAt(0), all = document.createRange();
    all.selectNodeContents(el);
    if (end) all.setEnd(r.endContainer, r.endOffset); else all.setEnd(r.startContainer, r.startOffset);
    return read(all.cloneContents()).length;
  };
  const point = (n) => {
    for (const [i, node] of [...el.childNodes].entries()) {
      const size = read(node).length;
      if (n <= size) return node.nodeType === 3 ? [node, n] : [el, n > 0 ? i + 1 : i];
      n -= size;
    }
    return [el, el.childNodes.length];
  };
  Object.defineProperties(el, { value: { get: () => read(el).replace(/\u00a0/g, " "), set: put }, selectionStart: { get: () => at(false) }, selectionEnd: { get: () => at(true) } });
  el.setSelectionRange = (a, b) => { const r = document.createRange(), sel = getSelection(); r.setStart(...point(a)); r.setEnd(...point(b)); sel.removeAllRanges(); sel.addRange(r); };
  put(value);
  el.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });
  el.addEventListener("drop", (e) => e.preventDefault());        // a dragged piece must not leave its name here
  el.addEventListener("input", () => { if (!el.value) el.replaceChildren(); onInput(el.value); });
  return el;
}
/** A field with "+ the subject" beside it while that is not in it. put(new text) is called for the button. */
export function withChips(field, blanks, put) {
  const missing = blanks.filter((b) => !field.value.includes(`{${b}}`));
  return [field, ...missing.map((b) => h("button", { type: "button", class: "pz-put", title: b === "what" ? "Puts in what you type each time you start it" : "Puts in the part that is worked on now",
    onclick: () => put(`${field.value} {${b}}`.trim()) }, `+ ${blankName(b)}`))];
}
