// Dragging a step in the Plan panel: above or below another one = beside it, onto it = under it, with all it holds (core/stack_view.py move).
let held = null;
const clear = () => document.querySelectorAll(".plan-row[data-drop]").forEach((x) => delete x.dataset.drop);

/** Makes a row movable. send = a click of his; the small steps of the app stay where they are. */
export function draggable(el, i, send) {
  if (i.small || String(i.id).startsWith("new-")) return el;
  el.draggable = true;
  el.addEventListener("dragstart", (e) => { held = i; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", i.what); el.classList.add("held"); e.stopPropagation(); });
  el.addEventListener("dragend", () => { held = null; el.classList.remove("held"); clear(); });
  el.addEventListener("dragover", (e) => {
    if (!held || held.id === i.id) return;
    e.preventDefault();
    const box = el.getBoundingClientRect(), part = (e.clientY - box.top) / box.height;
    clear();
    el.dataset.drop = part < 0.3 ? "before" : part > 0.7 ? "after" : "under";
  });
  el.addEventListener("dragleave", (e) => { if (!el.contains(e.relatedTarget)) delete el.dataset.drop; });
  el.addEventListener("drop", (e) => {
    e.preventDefault();
    const where = el.dataset.drop, what = held;
    clear();
    if (what && where && what.id !== i.id) send({ do: "move", item: what.id, to: i.id, where });
  });
  return el;
}

/** For the keyboard: the steps beside it, to go one up or down. */
export function beside(plan, i) {
  const all = plan.items.filter((x) => x.parent === i.parent && !x.small), at = all.findIndex((x) => x.id === i.id);
  return { up: all[at - 1], down: all[at + 1] };
}
