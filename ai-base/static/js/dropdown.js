// Custom dropdown — replaces <select>. Exports dropdown({label, shown, choices, onPick}).
import { h } from "./api.js";

export function dropdown({ label, shown, value, choices, onPick }) {
  const box = document.createElement("div");
  box.className = "ms-dd";

  const btn = h("button", { type: "button", class: "ms-dd-btn" }, shown);
  btn.setAttribute("aria-label", label);
  const list = h("ul", { class: "ms-dd-list hidden" });

  for (const c of choices) {
    const li = h("li", { class: "ms-dd-item" + (c === value ? " ms-dd-cur" : "") },
      h("button", { type: "button" }, c));
    li.querySelector("button").onclick = () => { onPick(c); box.remove(); };
    list.append(li);
  }

  btn.onclick = (e) => { e.stopPropagation(); list.classList.toggle("hidden"); };
  document.addEventListener("click", (e) => { if (!box.contains(e.target)) list.classList.add("hidden"); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") list.classList.add("hidden"); });

  box.append(btn, list);
  return box;
}
