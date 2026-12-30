// The question before a chat is deleted that has a folder of its own or in which a project was begun: what goes, what stays (web/api_chat_folder.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";

const few = (names) => names.slice(0, 6).join(", ") + (names.length > 6 ? ` and ${names.length - 6} more` : "");

/** true = the chat may go. stop() ends a reply that is still being written. */
export async function leaves(id, title, stop) {
  let d;
  try { d = await api("/api/chat-folder?chat=" + encodeURIComponent(id)); } catch (e) { return ask(`Delete this chat? The app could not look for its folder (${e.message}), so a folder of it would stay.`); }
  if (!d.own && !d.project) return true;               // nothing hangs on it: as always
  const p = d.project;
  if (!p && d.goes === "all" && !d.files) {           // nothing was made in it: nothing to ask (his word 12-29 20:17)
    stop();
    await api("/api/chat-folder", { chat: id, leave: { goes: d.goes, files: d.files }, keep: false });
    return true;
  }
  return new Promise((done) => {
    const line = h("div", { class: "warn small", role: "status" }), box = h("dialog", { class: "dialog", "aria-label": "Delete chat" });
    const end = (yes) => { box.close(); box.remove(); done(yes); };
    const go = async (keep) => {
      line.textContent = "Working…";
      stop();
      try { await api("/api/chat-folder", { chat: id, ...(p ? { project: p } : { leave: { goes: d.goes, files: d.files } }), keep }); end(true); } catch (e) { line.textContent = e.message; }
    };
    const files = (n) => `${n} file${n === 1 ? "" : "s"}`;
    const also = p ? [[p.notes, "note"], [p.ideas, "idea on its roadmap", "ideas on its roadmap"], [p.cards, "thing it learned", "things it learned"]].filter(([n]) => n).map(([n, one, many]) => `${n} ${n === 1 ? one : many || one + "s"}`) : [];
    const what = p ? [h("p", {}, `Only this chat uses the project "${p.name}". Keep it, or delete everything it made?`), h("p", { class: "muted small" }, `${p.folder}: ${files(p.files)}${also.length ? `, and ${also.join(", ")}` : ""}. The folder lies in the app's trash for ${p.days} days (General, Storage). There you can put it back.`)]
      : d.goes === "all" ? [h("p", {}, `Its folder goes too: ${d.folder}`),
      h("p", {}, d.files ? `${files(d.files)}, ${d.helpers} of them helper files.` : "It is empty."),
      d.results.length ? h("p", {}, h("b", {}, "Files made for you: "), few(d.results)) : "",
      h("p", { class: "muted small" }, `It lies in the app's trash for ${d.days} days (General, Storage). There you can put it back.`)]
      : d.goes === "helpers" ? [h("p", {}, `${files(d.helpers)} the model made for itself go to the app's trash for ${d.days} days.`), h("p", {}, `The rest of the folder stays, because ${d.why}.`), h("p", { class: "muted small" }, d.folder)]
        : [h("p", {}, `Its folder stays, because ${d.why}.`), h("p", { class: "muted small" }, d.folder)];
    const button = (text, act, main) => h("button", { type: "button", class: "btn small" + (main ? " primary" : ""), onclick: act }, text);
    if (p) box.append(h("h3", {}, `Delete "${title}"?`), ...what, line, h("div", { class: "row" }, button("Delete the chat, keep the project", () => go(true), true), button("Delete both", () => go(false)), button("Cancel", () => end(false))));
    else box.append(h("h3", {}, `Delete "${title}"?`), ...what, line, h("div", { class: "row" },
      button(d.goes === "all" ? "Delete chat and folder" : d.goes === "helpers" ? "Delete chat and helper files" : "Delete chat", () => go(false)),
      d.goes === "nothing" ? "" : button("Delete chat, keep the folder", () => go(true)), button("Cancel", () => end(false), true)));
    box.addEventListener("cancel", (e) => { e.preventDefault(); end(false); });
    document.body.append(box);
    box.showModal();
  });
}
