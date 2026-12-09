// Draws ONE setting row from a catalog entry. No setting names in here.
// Grey = not set here. Editing sets it. The arrow puts it back.
import { h, fmt } from "./api.js";

// Where the value in use comes from, and what it is.
// v = this setting from /api/config/values. info = facts read from the model file.
export function origin(entry, v, isQuant, info) {
  if (isQuant && v?.quant_raw != null) return { value: v.quant_raw, from: "this quant", own: true };
  if (v?.app_raw != null) return { value: v.app_raw, from: "my all-models default", own: !isQuant };
  if (v?.source?.startsWith("environment")) return { value: null, from: v.source, own: false };
  const fact = info?.[entry.max_from];
  if (fact && entry.default_text.includes("from model")) return { value: null, fact, from: "model file", own: false };
  return { value: null, from: "llama.cpp default", own: false };
}

const show = (value) => (value === true ? "on" : value === false ? "off" : String(value));

function control(entry, o, save) {
  if (entry.type === "switch" || entry.type === "bool") {
    const on = o.value != null ? o.value === true : entry.default_text.startsWith("on");
    const box = h("input", { type: "checkbox", role: "switch", "aria-label": entry.label });
    box.checked = on;
    box.onchange = () => save(box.checked);
    return h("label", { class: "ms-switch" }, box, h("span", {}));
  }
  if (entry.type === "choice") {
    const sel = h("select", { class: "ms-input", "aria-label": entry.label },
      h("option", { value: "" }, `default (${entry.default_text})`),
      entry.choices.map((c) => h("option", { value: c }, c)));
    sel.value = o.value ?? "";
    sel.onchange = () => save(sel.value);
    return sel;
  }
  const shown = o.value != null ? show(o.value) : "";
  const box = h("input", { class: "ms-input", type: "text", "aria-label": entry.label,
    placeholder: o.fact ? String(o.fact) : entry.default_text });
  box.value = shown;
  box.onchange = () => save(box.value.trim()); // fires on Enter or on leaving the box
  return box;
}

// save(value) stores it; value "" means: back to the default.
export function settingRow(entry, o, save) {
  const used = o.value != null ? show(o.value) : o.fact ? fmt(o.fact) : entry.default_text;
  const help = h("div", { class: "ms-helptext hidden" }, entry.help, h("code", {}, entry.flag));
  const error = h("div", { class: "ms-error hidden" });
  const submit = (value) => save(value).catch((e) => {
    error.textContent = e.message;
    error.classList.remove("hidden");
  });
  return h("div", { class: "ms-row" + (o.own ? " own" : ""), "data-id": entry.id },
    h("div", { class: "ms-name" },
      h("span", {}, entry.label),
      h("button", { class: "ms-icon", type: "button", title: "What is this?",
        onclick: () => help.classList.toggle("hidden") }, "?")),
    h("div", { class: "ms-source" }, `${used} · ${o.from}`),
    h("div", { class: "ms-ctrl" }, control(entry, o, submit)),
    h("button", { class: "ms-icon ms-reset", type: "button", title: "Back to default",
      disabled: !o.own, onclick: () => submit("") }, "↺"),
    help, error);
}
