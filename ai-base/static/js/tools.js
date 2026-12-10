// Tools page: llama.cpp chat tool checkboxes, MCP config input.
import { api, $ } from "./api.js";

export function init() {
  $("#mcpConfig").oninput = saveMcp;
}

export async function onShow() {
  try {
    const data = await api("/api/chat-options");
    renderTools(data.tools || []);
    $("#mcpConfig").value = data.mcp_config || "";
    $("#mcpHint").textContent = "";
  } catch (e) {
    $("#mcpHint").textContent = e.message;
  }
}

function renderTools(tools) {
  const container = $("#toolsList");
  container.replaceChildren();
  for (const tool of tools) {
    const row = document.createElement("label");
    row.className = "check";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = tool.on;
    cb.dataset.id = tool.id;
    cb.onchange = () => toggleTool(tool.id, cb.checked);

    const label = document.createTextNode(tool.label);
    if (tool.risky) {
      row.append(cb, " ", label, " ");
      const warn = document.createElement("span");
      warn.style.color = "var(--warn)";
      warn.textContent = " (can change your computer)";
      row.append(warn);
    } else {
      row.append(cb, " ", label);
    }
    container.appendChild(row);
  }
}

async function toggleTool(id, checked) {
  if (checked) {
    // Check risky tools with confirm
    const data = await api("/api/chat-options");
    const tool = (data.tools || []).find((t) => t.id === id);
    if (tool && tool.risky) {
      if (!confirm("This lets the model change files or run commands. Turn on?")) {
        // Revert checkbox
        const cb = document.querySelector(`#toolsList input[data-id="${id}"]`);
        if (cb) cb.checked = false;
        return;
      }
    }
  }
  saveTools();
}

async function saveTools() {
  const cbs = $("#toolsList").querySelectorAll("input[type=checkbox]");
  const ids = Array.from(cbs).filter((cb) => cb.checked).map((cb) => cb.dataset.id);
  try {
    await api("/api/chat-options", { tools: ids });
  } catch (e) {
    $("#mcpHint").textContent = e.message;
  }
}

async function saveMcp() {
  const val = $("#mcpConfig").value.trim();
  try {
    await api("/api/chat-options", { mcp_config: val });
    $("#mcpHint").textContent = "";
  } catch (e) {
    $("#mcpHint").textContent = e.message;
  }
}
