// Model Settings page: per-quant settings rows from the catalog, Context group only.
import { api, h, $ } from "./api.js";

let catalog = null;
let modelList = null;
let currentModel = "";
let currentQuant = ""; // empty = "All models"

export function init() {}

export async function onShow(state) {
  if (!catalog) {
    try {
      const resp = await api("/api/config/catalog");
      catalog = resp.catalog || [];
    } catch (e) {
      $("settingsMsg").textContent = "Failed to load settings catalog: " + e.message;
      return;
    }
  }
  if (state && state.models) {
    modelList = state.models.models || [];
  } else {
    try { modelList = (await api("/api/models")).models || []; } catch {}
  }
  renderSelector();
  currentModel = "";
  currentQuant = "";
  renderRows();
}

export function onState(state) {
  if (state && state.models) modelList = state.models.models || [];
  if (currentQuant) renderRows();
}

// --- Model / Quant selector ---

function renderSelector() {
  const sel = $("msSelector");
  sel.replaceChildren(...buildSelectors());
  $("msSelector").onchange = handleSelectorChange;
}

function buildSelectors() {
  const els = [h("option", { value: "" }, "All models")];
  if (modelList) {
    modelList.forEach((m) => els.push(h("option", { value: m.id }, m.name)));
  }
  return els;
}

async function handleSelectorChange() {
  currentModel = $("msSelector").value;
  buildQuantSelector();
  renderRows();
}

function buildQuantSelector() {
  const qs = $("msQuantSel");
  qs.replaceChildren();
  if (!currentModel) {
    qs.classList.add("hidden");
    return;
  }
  qs.classList.remove("hidden");
  const m = modelList.find((x) => x.id === currentModel);
  if (!m || !m.quants.length) {
    qs.innerHTML = "<option>(no quants)</option>";
    return;
  }
  const optAll = document.createElement("option");
  optAll.value = "";
  optAll.textContent = "All quants";
  qs.appendChild(optAll);
  m.quants.forEach((q) => {
    const o = document.createElement("option");
    o.value = q.key;
    o.textContent = `${q.quant} (${q.size_gb}GB)`;
    if (q.key === currentQuant) o.selected = true;
    qs.appendChild(o);
  });
  qs.onchange = () => { currentQuant = qs.value; renderRows(); };
}

// --- Setting rows from catalog ---

function getContextGroup() {
  return (catalog || []).find((g) => g.name === "context");
}

async function renderRows() {
  const grp = getContextGroup();
  const container = $("msRows");
  container.replaceChildren();
  if (!grp || !grp.settings.length) {
    container.append(h("div", { class: "empty" }, "No context settings found."));
    return;
  }
  let values = null;
  try {
    const qParam = currentQuant || "_all";
    values = (await api("/api/config/values?quant=" + encodeURIComponent(qParam))).values || [];
  } catch (e) {
    container.append(h("div", { class: "error" }, e.message));
    return;
  }
  const byId = {};
  values.forEach((v) => { byId[v.id] = v; });
  grp.settings.forEach((entry) => {
    container.append(buildRow(entry, byId[entry.id]));
  });
}

function buildRow(entry, resolved) {
  const scope = currentQuant ? "quants" : "app";
  const isOverridden = resolved && (resolved.app_raw != null || resolved.quant_raw != null);
  return h("div", { class: "ms-row" },
    h("div", { class: "ms-label" },
      entry.label,
      entry.help ? h("button", { class: "ms-help-btn", title: entry.help, onclick: () => showHelp(entry) }, "?") : ""
    ),
    h("label", { class: "ms-check" },
      h("input", { type: "checkbox", checked: isOverridden, onchange: (e) => toggleOverride(e, entry, scope) }),
      "Override"
    ),
    buildControl(entry, resolved, isOverridden, scope),
    h("small", { class: "ms-source" },
      resolved ? `Using: ${resolved.value != null ? resolved.value : "(from model)"} (from ${resolved.source})`
        : `Default: ${entry.default_text}`
    ),
    h("div", { class: "error hidden", id: "msErr-" + entry.id })
  );
}

function buildControl(entry, resolved, overridden, scope) {
  if (!overridden) {
    return h("div", { class: "ms-ctrl" },
      h("span", { class: "muted small" }, entry.default_text),
      h("input", { type: "hidden", id: "msVal-" + entry.id, value: "", disabled: true })
    );
  }
  const val = resolved ? resolved.value : null;
  const inputId = "msVal-" + entry.id;

  if (entry.type === "bool" || entry.type === "switch") {
    return h("div", { class: "ms-ctrl" },
      h("label", { class: "check" },
        h("input", { type: "checkbox", id: inputId, checked: !!val, onchange: () => saveValue(entry, scope) }),
        val ? "on" : "off"
      ),
      h("span", { class: "muted small" }, val ? "on" : "off")
    );
  }
  if (entry.type === "choice") {
    const opts = entry.choices.map((c) => h("option", { value: c, selected: c === val }, c));
    return h("div", { class: "ms-ctrl" },
      h("select", { id: inputId, onchange: () => saveValue(entry, scope) }, ...opts),
      h("span", { class: "muted small" }, val || entry.default_text)
    );
  }
  // int, float, text, path — all use a text input (may accept words like auto)
  return h("div", { class: "ms-ctrl" },
    h("input", { type: "text", id: inputId, value: val != null ? String(val) : "", placeholder: entry.default_text,
      onchange: () => saveValue(entry, scope), onkeydown: (e) => e.key === "Enter" && saveValue(entry, scope) }),
    h("span", { class: "muted small" }, entry.type === "int" || entry.type === "float" ? "(whole number)" : "")
  );
}

async function toggleOverride(e, entry, scope) {
  const checked = e.target.checked;
  if (!checked) {
    try {
      const body = { scope, id: entry.id };
      if (scope === "quants") body.quant = currentQuant;
      await api("/api/config/clear", body);
    } catch {}
    renderRows();
  } else {
    renderRows();
    setTimeout(() => {
      const inp = $(`msVal-${entry.id}`);
      if (inp) inp.focus();
    }, 50);
  }
}

async function saveValue(entry, scope) {
  const errEl = $("msErr-" + entry.id);
  errEl.classList.add("hidden");
  errEl.textContent = "";

  const inp = $(`msVal-${entry.id}`);
  if (!inp) return;
  let value;
  if (entry.type === "bool" || entry.type === "switch") {
    value = inp.checked;
  } else {
    value = inp.value.trim();
  }

  try {
    const body = { scope, id: entry.id, value };
    if (scope === "quants") body.quant = currentQuant;
    await api("/api/config/value", body);
    renderRows();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
}

function showHelp(entry) {
  if (!entry.help) return;
  alert(`${entry.label}\n\n${entry.help}`);
}
