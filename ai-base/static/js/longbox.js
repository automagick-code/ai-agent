// Long task checkbox on the Chat screen.
import { api } from "./api.js";

let box = null;

export async function init() {
  box = document.getElementById("longTask");
  if (!box) return;
  try {
    const data = await api("/api/agent/options");
    box.checked = data.long_task;
  } catch {
    box.checked = false;
  }
  box.onchange = async () => {
    try { await api("/api/agent/options", { long_task: box.checked }); } catch { /* ignore */ }
  };
}
