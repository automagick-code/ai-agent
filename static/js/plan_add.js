// The little box where he writes a new step: in the list (plan_panel.js) and in the card of a step (plan_card.js).
import { h } from "./api.js";

/** ask = the grey words in it. add(text) and stop() are called once he is ready; typed(text) at every letter. */
export function addBox({ ask, value = "", typed = () => {}, add, stop }) {
  const go = () => { if (box.value.trim()) add(box.value.trim()); else box.focus(); };
  const box = h("textarea", { rows: 2, "aria-label": ask, placeholder: ask, oninput: () => typed(box.value),
    onkeydown: (e) => { if (e.key === "Escape") { e.stopPropagation(); stop(); } else if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } } });
  box.value = value;
  return h("div", { class: "plan-edit" }, box, h("div", { class: "plan-buttons" },
    h("button", { type: "button", class: "btn small primary", onclick: go }, "Add"), h("button", { type: "button", class: "btn small", onclick: stop }, "Cancel")));
}
