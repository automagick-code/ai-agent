// "Another model for looking" on the page "Your browser": which model looks at websites (core/sight_switch.py). Whether it is changed at all stands in the row above it.
import { h } from "./api.js";

/** e: {chosen, models: [{key, label}], best}; send brings the choice to the app. */
export function eyesRow(e, send) {
  const none = !e.models.length, gone = e.chosen && !e.models.some((m) => m.key === e.chosen);
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "The model that looks"), h("div", { class: "muted small" }, none ? "No model here can see. It needs its \"mmproj\" file beside it; the Model library fetches both."
    : gone ? "The one you chose is not on this PC any more." : e.chosen ? "Your choice." : e.best ? `Best in the tests: ${e.best}.` : "Not enough tests yet, so nothing is changed. Choose one, or run \"Websites, by sight\" with two models (Model management).")),
  h("select", { "aria-label": "The model that looks at websites", disabled: none, onchange: (x) => send({ eyes: x.target.value }) }, h("option", { value: "" }, "The best in the tests"), e.models.map((m) => h("option", { value: m.key, selected: m.key === e.chosen }, m.label))));
}
