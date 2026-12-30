// Draws ONE setting row from a catalog entry. No setting names in here.
// The value always shows its real number. Its look says where it comes from (see src-* in model_settings.css):
//   set = saved here, template = from the all-models defaults, gguf = from the model file, llama = llama.cpp's own.
// Putting a value back to what is underneath it clears the saved value.
import { h } from "./api.js";
import { fit } from "./on_screen.js";
import { dropdown } from "./dropdown.js";
import * as tokens from "./tokens.js";

// Where the value in use comes from. v = this setting from /api/config/values. info = facts from the model file.
// below = the value the layer underneath would give (null = llama.cpp's own default).
export function origin(entry, v, isQuant, info) {
  const below = isQuant ? v?.app_raw ?? null : null;
  if (isQuant && v?.quant_raw != null) return { value: v.quant_raw, kind: "set", own: true, from: "set here (this quant)", below };
  if (v?.app_raw != null) {
    return isQuant ? { value: v.app_raw, kind: "template", from: "Default template (all models)", below }
      : { value: v.app_raw, kind: "template", own: true, from: "Default template (all models)", below };
  }
  if (v?.source?.startsWith("environment")) return { value: null, kind: "llama", from: v.source, below };
  if (v?.source === "memory-saving start") return { value: v.value, kind: "llama", from: "the app's memory-saving start (Model management, When and how)", below };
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
    return h("span", { class: "ms-slider-wrap" }, bar, num, "");
  }
  const size = entry.id === "ctx_size", put = (v) => (size && /^\d+$/.test(String(v)) && Number(v) >= 1024 ? tokens.show(v) : show(v));      // 32K instead of 32768
  const real = o.value != null ? put(o.value) : o.fact ? put(o.fact) : entry.default_text;
  if (entry.type === "choice") {
    const reset = o.below != null ? show(o.below) : entry.default_text;
    return dropdown({ label: entry.label, shown: real, value: o.value != null ? show(o.value) : null, choices: entry.choices,
      onPick: (c) => save(c === reset ? "" : c) });
  }
  const under = o.value == null ? real : o.below != null ? put(o.below) : entry.default_text;
  const box = h("input", { class: "ms-input", type: "text", "aria-label": entry.label, placeholder: under });
  box.value = o.value != null ? put(o.value) : "";
  box.oninput = () => { if (!box.value) box.placeholder = "default: " + (o.below != null ? put(o.below) : entry.default_text); };
  box.onchange = () => { const text = box.value.trim(), n = size ? tokens.read(text) : ""; save(n === "" ? text : String(n)); }; // Enter or leaving the box; empty = back to what is underneath
  return box;
}

const closePops = (except) => document.querySelectorAll(".ms-pop:not(.hidden)")
  .forEach((p) => p !== except && p.classList.add("hidden"));
document.addEventListener("click", (e) => { if (!e.target.closest(".ms-row")) closePops(); });

// save(value) stores it; value "" means: back to the default.
export function settingRow(entry, o, v, modelInfo, save) {
  const lines = ["Now: " + o.from, "llama.cpp default: " + entry.default_text];
  if (o.kind !== "template" && v?.app_raw != null) lines.push("Default template: " + show(v.app_raw));
  if (o.kind !== "gguf" && modelInfo?.[entry.max_from] != null) lines.push("The model file says: " + modelInfo[entry.max_from]);
  const help = h("div", { class: "ms-pop hidden" }, h("div", { class: "ms-help" }, entry.help),
    h("div", { class: "ms-from" }, lines.join("\n")), h("code", {}, entry.flag));
  const reset = o.own ? h("button", { class: "ms-reset", type: "button", title: "Back to default", onclick: () => submit("") }, "↺") : "";
  const error = h("div", { class: "ms-error hidden" });
  const toggle = (pop) => () => { closePops(pop); pop.classList.toggle("hidden"); fit(pop); };
  const submit = (value) => save(value).catch((e) => {
    error.textContent = e.message;
    error.classList.remove("hidden");
  });
  const isSwitch = entry.type === "switch" || entry.type === "bool";
  return h("div", { class: `ms-row src-${o.kind}`, "data-id": entry.id },
    h("div", { class: "ms-name" },
      h("span", { class: "ms-label" }, entry.label),
      h("button", { class: "ms-icon", type: "button", title: "What is this?", onclick: toggle(help) }, "?")),
    h("div", { class: "ms-right" }, reset, h("div", { class: "ms-ctrl" + (isSwitch ? "" : " pill") }, control(entry, o, submit))),
    help, error);
}
