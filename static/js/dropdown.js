// Custom dropdown — replaces <select>. Exports dropdown({label, shown, choices, onPick}).
import { fit } from "./on_screen.js";
import { h } from "./api.js";

// Close every open list when clicking outside (once).
document.addEventListener("click", (e) => {
  document.querySelectorAll(".ms-dd-list:not([hidden])").forEach(list => {
    if (!list.contains(e.target)) list.classList.add("hidden");
  });
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape")
    document.querySelectorAll(".ms-dd-list:not([hidden])").forEach(list => list.classList.add("hidden"));
});

export function dropdown({ label, shown, value, choices, onPick }) {
  const box = document.createElement("div");
  box.className = "ms-dd";

  const btn = h("button", { type: "button", class: "ms-dd-btn" }, shown);
  btn.setAttribute("aria-label", label);
  const list = h("ul", { class: "ms-dd-list hidden" });

  for (const c of choices) {
    const li = h("li", { class: "ms-dd-item" + (c === value ? " ms-dd-cur" : "") },
      h("button", { type: "button" }, c));
    li.querySelector("button").onclick = () => { list.classList.add("hidden"); onPick(c); };
    list.append(li);
  }

  btn.onclick = (e) => { e.stopPropagation(); list.classList.toggle("hidden"); fit(list); };

  box.append(btn, list);
  return box;
}
