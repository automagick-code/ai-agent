// Draws ONE setting row from a catalog entry. No setting names in here.
// The value always shows its real number. Its look says where it comes from (see src-* in model_settings.css):
//   set = saved here, template = from the all-models defaults, gguf = from the model file, llama = llama.cpp's own.
// Putting a value back to what is underneath it clears the saved value.
import { h } from "./api.js";
import { dropdown } from "./dropdown.js";

// Where the value in use comes from. v = this setting from /api/config/values. info = facts from the model file.
// below = the value the layer underneath would give (null = llama.cpp's own default).
export function origin(entry, v, isQuant, info) {
  const below = isQuant ? v?.app_raw ?? null : null;
  if (isQuant && v?.quant_raw != null) return { value: v.quant_raw, kind: "set", from: "set here (this quant)", below };
  if (v?.app_raw != null) {
    return isQuant ? { value: v.app_raw, kind: "template", from: "Default template (all models)", below }
      : { value: v.app_raw, kind: "set", from: "set here (all models)", below };
  }
  if (v?.source?.startsWith("environment")) return { value: null, kind: "llama", from: v.source, below };
  const fact = info?.[entry.max_from];
  if (fact && entry.default_text.includes("from model")) return { value: null, fact, kind: "gguf", from: "the .gguf file", below };
  return { value: null, kind: "llama", from: "llama.cpp's own default", below };
}

const show = (value) => (value === true ? "on" : value === false ? "off" : String(value));

function control(entry, o, save) {
  const base = o.below != null ? o.below : entry.default_text.startsWith("on") ? true : entry.default_text === "off" ? false : null;
  if (entry.type === "switch" || entry.type === "bool") {
    const box = h("input", { type: "checkbox", role: "switch", "aria-label": entry.label });
    box.checked = o.value != null ? o.value === true : base === true;
    box.onchange = () => save(box.checked === base ? "" : box.checked);
    return h("label", { class: "ms-switch" }, box, h("span", {}));
  }
  if (entry.slider) {
    const start = o.value != null ? Number(o.value) : parseInt(entry.default_text, 10);
    const bar = h("input", { type: "range", min: entry.min, max: entry.max, value: start, class: "ms-slider", "aria-label": entry.label });
    const num = h("span", {}, start + "%");
    bar.oninput = () => { num.textContent = bar.value + "%"; };
    bar.onchange = () => save(String(bar.value));
    return h("span", { class: "ms-slider-wrap" }, bar, num, o.value != null ? h("button", { class: "link", type: "button", title: "Back to default", onclick: () => save("") }, "↺") : "");
  }
  const real = o.value != null ? show(o.value) : o.fact ? String(o.fact) : entry.default_text;
  if (entry.type === "choice") {
    const reset = o.below != null ? show(o.below) : entry.default_text;
    return dropdown({ label: entry.label, shown: real, value: o.value != null ? show(o.value) : null, choices: entry.choices,
      onPick: (c) => save(c === reset ? "" : c) });
  }
  const under = o.value == null ? real : o.below != null ? show(o.below) : entry.default_text;
  const box = h("input", { class: "ms-input", type: "text", "aria-label": entry.label, placeholder: under });
  box.value = o.value != null ? show(o.value) : "";
  box.oninput = () => { if (!box.value) box.placeholder = "default: " + (o.below != null ? show(o.below) : entry.default_text); };
  box.onchange = () => save(box.value.trim()); // Enter or leaving the box; empty = back to what is underneath
  return box;
}

const closePops = (except) => document.querySelectorAll(".ms-pop:not(.hidden)")
  .forEach((p) => p !== except && p.classList.add("hidden"));
document.addEventListener("click", (e) => { if (!e.target.closest(".ms-row")) closePops(); });

// save(value) stores it; value "" means: back to the default.
export function settingRow(entry, o, v, modelInfo, save) {
  const others = [];
  if (o.kind !== "template" && v?.app_raw != null) others.push("template " + show(v.app_raw));
  if (o.kind !== "gguf" && modelInfo?.[entry.max_from] != null) others.push("file says " + modelInfo[entry.max_from]);
  if (o.kind !== "llama") others.push("llama.cpp: " + entry.default_text);
  const pop = h("div", { class: "ms-pop hidden" },
    "From: ", h("span", { class: "ms-from" }, o.from),
    others.length > 0 ? [h("br"), "Others: ", h("span", {}, others.join(" · "))] : "");
  const help = h("div", { class: "ms-pop hidden" }, entry.help, h("code", {}, entry.flag));
  const error = h("div", { class: "ms-error hidden" });
  const toggle = (pop) => () => { closePops(pop); pop.classList.toggle("hidden"); };
  const submit = (value) => save(value).catch((e) => {
    error.textContent = e.message;
    error.classList.remove("hidden");
  });
  const isSwitch = entry.type === "switch" || entry.type === "bool";
  return h("div", { class: `ms-row src-${o.kind}`, "data-id": entry.id },
    h("div", { class: "ms-name" },
      h("span", { class: "ms-label" }, entry.label),
      h("button", { class: "ms-icon", type: "button", title: "Where this value comes from", onclick: toggle(pop) }, "i"),
      h("button", { class: "ms-icon", type: "button", title: "What is this?", onclick: toggle(help) }, "?")),
    h("div", { class: "ms-ctrl" + (isSwitch ? "" : " pill") }, control(entry, o, submit)),
    pop, help, error);
}
