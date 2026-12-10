// Chat settings page: chat mode pills, system prompt select/save/default.
import { api, $ } from "./api.js";

let currentMode = "agent";
let currentQuant = "";
let lastPromptText = "";

export function init(showView) {
  // Pill buttons
  document.querySelectorAll("#chatModePills .pill").forEach((btn) => {
    btn.onclick = async () => {
      const mode = btn.dataset.mode;
      currentMode = mode;
      document.querySelectorAll("#chatModePills .pill").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      try {
        await api("/api/chat-options", { chat_mode: mode });
      } catch (e) {
        $(`promptStatus`).textContent = e.message;
      }
    };
  });

  // Prompt select change
  $("#promptQuant").onchange = loadPrompt;

  // Save button
  $("#promptSave").onclick = savePrompt;

  // Use default button
  $("#promptDefault").onclick = useDefault;
}

export async function onShow() {
  try {
    const [settingsData, modelsData] = await Promise.all([
      api("/api/chat-options"),
      api("/api/models"),
    ]);
    currentMode = settingsData.chat_mode || "agent";
    // Update pills
    document.querySelectorAll("#chatModePills .pill").forEach((btn) => {
      btn.classList.toggle("selected", btn.dataset.mode === currentMode);
    });

    // Populate quant select
    const select = $("#promptQuant");
    const existing = select.value;
    select.innerHTML = '<option value="">Default (all models)</option>';
    if (modelsData.models) {
      for (const model of modelsData.models) {
        for (const quant of model.quants) {
          const opt = document.createElement("option");
          opt.value = quant.key;
          opt.textContent = `${model.name} · ${quant.quant}`;
          select.appendChild(opt);
        }
      }
    }

    // Pick running model if available, else default
    if (!existing) {
      const server = settingsData.server || modelsData.server;
      // Use state to find running model — check via server status key
      // We'll let onState handle the initial selection; just pick "" for now
      select.value = "";
    }

    loadPrompt();
  } catch (e) {
    $(`promptStatus`).textContent = e.message;
  }
}

export function onState(state) {
  // Only update the select value if a model is running — do NOT reload textarea.
  if (!state || state.server.state !== "ready") return;
  const key = state.server.key || "";
  const select = $("#promptQuant");
  if (key && select.querySelector(`option[value="${key}"]`)) {
    select.value = key;
  }
}

async function loadPrompt() {
  const quant = $("#promptQuant").value;
  currentQuant = quant;
  try {
    const data = await api("/api/prompt" + (quant ? `?quant=${encodeURIComponent(quant)}` : ""));
    lastPromptText = data.text || "";
    $("#promptText").value = lastPromptText;
    // Editing label
    if (!quant) {
      $("#editingLabel").textContent = "Editing: Default (all models)";
    } else {
      const opt = $("#promptQuant").querySelector(`option[value="${quant}"]`);
      $("#editingLabel").textContent = `Editing: ${opt ? opt.textContent : quant}`;
    }
    // Show/hide "Use default" button
    const hasOwn = data.own === true;
    const isEmpty = !(data.text || "").trim();
    $("#promptDefault").style.display = (quant && hasOwn) ? "" : "none";
    // Status text
    if (hasOwn) {
      $("#promptStatus").textContent = "This model has its own text.";
    } else if (isEmpty) {
      $("#promptStatus").textContent = "Used by every model without its own text.";
    } else {
      $("#promptStatus").textContent = "Using the default text. Save to give this model its own.";
    }
    // File path
    $("#promptFile").textContent = data.file || "";
  } catch (e) {
    $("#promptStatus").textContent = e.message;
  }
}

async function savePrompt() {
  const quant = currentQuant;
  const text = $("#promptText").value;
  try {
    await api("/api/prompt", { quant, text });
    // Refresh the UI state after save
    loadPrompt();
  } catch (e) {
    $("#promptStatus").textContent = e.message;
  }
}

async function useDefault() {
  const quant = currentQuant;
  try {
    await api("/api/prompt", { quant, use_default: true });
    loadPrompt();
  } catch (e) {
    $("#promptStatus").textContent = e.message;
  }
}
