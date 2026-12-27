// Questions in the look of the app, in place of the small grey boxes of the browser ("127.0.0.1:8765 says", 12-27).
import { h } from "./api.js";

function open(body, buttons) {
  return new Promise((done) => {
    const box = h("dialog", { class: "ask-box", "aria-label": "Question" });
    const end = (value) => { box.close(); box.remove(); done(value); };
    box.append(h("form", { method: "dialog", onsubmit: (e) => { e.preventDefault(); end(buttons.at(-1)[1]()); } }, ...body, h("div", { class: "row ask-buttons" }, buttons.map(([label, value], n) => {
      const last = n === buttons.length - 1;
      return h("button", { type: last ? "submit" : "button", class: "btn small" + (last ? " primary" : ""), ...(last ? {} : { onclick: () => end(value()) }) }, label);
    }))));
    box.oncancel = (e) => { e.preventDefault(); end(buttons[0][1]()); };
    box.onclick = (e) => { if (e.target === box) end(buttons[0][1]()); };      // a click beside it = no
    document.body.append(box);
    box.showModal();
    (box.querySelector("input") || box.querySelector(".primary")).focus();
  });
}
const lines = (text) => String(text).split(/\n+/).map((t, n) => h("p", { class: n ? "muted small" : "" }, t));

/** true or false. yes: what the button says; without it the first word of the question ("Delete", "Remove"). */
export const ask = (text, yes = "") => open(lines(text), [["Cancel", () => false], [yes || (/^(Delete|Remove|Forget|Restart|Stop|Take|Put)\b/.exec(text)?.[1] ?? "Yes"), () => true]]);
/** The typed text, or null. */
export function askText(text, value = "") {
  const box = h("input", { value, "aria-label": text, style: "width:100%" });
  return open([...lines(text), box], [["Cancel", () => null], ["OK", () => box.value]]);
}
