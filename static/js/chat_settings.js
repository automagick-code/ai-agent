// Roles: switchable prompts. Built-in roles can be reset; your own can be deleted.
import { api, h, $ } from "./api.js";
import { drawLong } from "./long_chats.js";
import { onShow as showNotes } from "./notes.js";

let name = "", info = null;
const say = (text) => { $("promptStatus").textContent = text; };

async function load(wanted) {
  info = await api("/api/roles" + (wanted ? "?name=" + encodeURIComponent(wanted) : ""));
  name = info.name;
  $("promptRole").replaceChildren(...info.roles.map((r) => h("option", { value: r, selected: r === name }, r + (r === info.current ? "  (in use)" : ""))));
  $("promptText").value = info.text;
  $("roleReset").textContent = info.builtin ? "Restore original" : "Delete role";
  $("previewText").classList.add("hidden");
}

export function init() {
  $("promptRole").onchange = () => load($("promptRole").value).catch((e) => say(e.message));
  $("promptSave").onclick = () => api("/api/roles", { name, text: $("promptText").value }).then(() => say("Saved.")).catch((e) => say(e.message));
  $("roleUse").onclick = () => api("/api/roles", { name, select: true }).then(() => load(name)).then(() => say("Now in use.")).catch((e) => say(e.message));
  $("roleReset").onclick = () => api("/api/roles", { name, delete: true }).then(() => load(info.builtin ? name : "")).then(() => say(info.builtin ? "Restored." : "Deleted.")).catch((e) => say(e.message));
  $("roleMake").onclick = () => {
    const made = $("roleNew").value.trim();
    if (!made) return say("Type a name first.");
    api("/api/roles", { name: made, text: $("promptText").value }).then(() => { $("roleNew").value = ""; return load(made); }).then(() => say("Created from the text above.")).catch((e) => say(e.message));
  };
  $("rolePreview").onclick = async () => {
    const p = $("previewText");
    p.textContent = (await api("/api/prompt/preview")).text || "(empty)";
    p.classList.toggle("hidden");
  };
}

export async function onShow() { try { say(""); showNotes(); drawLong($("longChats")); await load(""); } catch (e) { say(e.message); } }
