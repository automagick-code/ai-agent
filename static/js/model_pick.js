// The choice of a model for one timed job or one job flow (core/model_for.py).
import { h } from "./api.js";

/** models: [{key, label}]; now: the key that is chosen, "" = the one that is loaded. One that is gone stays in the list and says so. */
export function modelPick(models, now, change) {
  const gone = now && !models.some((m) => m.key === now) ? [[now, `${now.split("::")[0].split(/[\\/]/).pop()} (not on this PC any more)`]] : [];
  return h("select", { "aria-label": "Model", onchange: (e) => change(e.target.value) }, [["", "The loaded one"], ...gone, ...models.map((m) => [m.key, m.label])].map(([v, t]) => h("option", { value: v, selected: v === now }, t)));
}
