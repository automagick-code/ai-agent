// The window "Project": what it has, saving a chat's own project, clearing out helper files, which other projects it uses, merging, and keeping a test project for real (web/api_projects.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { offerRow } from "./pytest_offer.js";

/** data() = the newest state; send(body) -> true when it worked, said() = what the app answered. */
export function openMore(data, send, said, chosen) {
  const box = h("dialog", { class: "dialog project-dialog", "aria-label": "Project" }), line = h("div", { class: "small", role: "status" });
  const close = () => { box.close(); box.remove(); };
  let into = "", toolsOpen = false;
  const act = async (body) => { line.textContent = "Working…"; await send(body); line.textContent = said(); draw(); };
  const own = async (body, chat = data().chat) => { line.textContent = "Working…"; let text; try { text = (await api("/api/chat-folder", { chat, ...body })).said; } catch (e) { text = e.message; } await send({ look: true }); line.textContent = text; draw(); };
  const day = (at) => new Date(at * 1000).toLocaleDateString([], { day: "numeric", month: "short" });

  function draw() {
    const d = data(), me = d.projects.find((p) => p.id === d.now), others = d.projects.filter((p) => p.id !== d.now);
    const only = d.also.filter((id) => !d.uses.includes(id)).map((id) => d.projects.find((p) => p.id === id)?.name).filter(Boolean);
    box.replaceChildren(...[h("h3", {}, me ? me.name : "This chat has no project"),
      me ? h("p", { class: "muted small" }, me.folder || "No folder", me.test ? " (made in a test run)" : "") : "",
      me?.test ? h("div", {}, h("button", { type: "button", class: "btn small", onclick: () => act({ real: me.id }) }, "Keep for real"),
        h("p", { class: "muted small" }, "Copies it, and the workflows and manuals for all projects, out of the test folder to your real projects.")) : "",
      me ? [h("h4", {}, "What it has"), d.kept.length ? h("ul", { class: "project-kept" }, d.kept.map((k) => h("li", {}, h("b", {}, k.name), k.about ? ` ${k.about}` : "", h("span", { class: "muted small" }, ` ${k.kind === "many" ? "" : k.kind + ", "}${day(k.at)}`))))
        : h("p", { class: "muted small" }, "Nothing yet. Workflows, research and documents made in its chats stand here, and every new chat of it is told about them.")] : "",
      me && d.chat_folder ? h("div", {}, h("h4", {}, "When this chat is deleted"), h("p", { class: "muted small" }, d.chat_folder.saved ? "This project is saved: it stays, and you are not asked." : d.chat_folder.asks ? "Was it begun in this chat and no other chat uses it, you are asked: keep it or delete all it made. Save it, and it simply stays." : "This folder was made for this chat. It goes to the app's trash with the chat, unless you save the project."),
        h("button", { type: "button", class: "btn small", onclick: () => own({ save: !d.chat_folder.saved }) }, d.chat_folder.saved ? "Do not save it any more" : "Save this project")) : "",
      me && d.helpers.files ? h("div", {}, h("h4", {}, "Helper files"), h("p", { class: "muted small" }, `${d.helpers.files} files the model made only for itself, in the folder _helpers. ` + (d.helpers.why ? `They stay: ${d.helpers.why}.` : "Your own files are not touched.")),
        d.helpers.why ? "" : h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Put ${d.helpers.files} helper files in the app's trash?`) && own({ clean: true }) }, "Clear them out")) : "",
      me && d.pytest?.length ? [h("h4", {}, "Tests that need pytest"), d.pytest.map((o) => offerRow(o, { more: d.pytest.length > 1 ? `In ${o.name}:` : "Some of its tests can not run without it.", no: false }))] : "",
      h("h4", {}, me ? "Projects it uses" : "Projects this chat uses"),
      h("p", { class: "muted small" }, "Their workflows, documents and results are at hand here. For example a Ghidra project, for every project that takes a program apart." + (only.length ? ` Comes along through them: ${only.join(", ")}.` : "")),
      others.length ? others.map((p) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: d.uses.includes(p.id),
        onchange: (e) => act({ also: e.target.checked ? [...d.uses, p.id] : d.uses.filter((x) => x !== p.id) }) }), h("span", {}, p.name))) : h("p", { class: "muted small" }, "There are no others yet."),
      me ? h("details", { open: toolsOpen, ontoggle: (e) => { toolsOpen = e.target.open; } }, h("summary", {}, `Tools in this project${d.tools.some((t) => t.here) ? ` (${d.tools.filter((t) => t.here).length} different here)` : ""}`),
        h("p", { class: "muted small" }, "Counts from the next new chat of this project. A tool that is off on the Tools page and on here exists only in this project."),
        d.tools.map((t) => h("label", { class: "project-tool" }, h("span", {}, t.name), h("select", { "aria-label": t.name, onchange: (e) => act({ tool: { name: t.name, state: e.target.value } }) },
          [["", `as usual (${t.usual === "named" ? "when I name it" : t.usual})`], ["on", "on"], ["ask", "ask me"], ["off", "off"]].map(([v, x]) => h("option", { value: v, selected: v === t.here }, x)))))) : "",
      me && others.length ? [h("h4", {}, "Merge"), h("p", { class: "muted small" }, `Puts all of ${me.name} into another project: files, workflows, chats and notes. The old folder stays until you delete it.`),
        h("div", { class: "row" }, h("select", { "aria-label": "Into which project", onchange: (e) => { into = e.target.value; } }, h("option", { value: "" }, "Into…"), others.map((p) => h("option", { value: String(p.id), selected: String(p.id) === into }, p.name))),
          h("button", { type: "button", class: "btn small", onclick: async () => { const to = others.find((p) => String(p.id) === into); if (to && await ask(`Put ${me.name} into ${to.name}?`)) act({ merge: { from: me.id, into: to.id } }); } }, "Merge"))] : "",
      line, h("div", { class: "row" }, h("button", { type: "button", class: "btn small primary", onclick: close }, "Close"))].flat(3).filter(Boolean));
  }
  draw();
  document.body.append(box);
  box.addEventListener("cancel", close);
  box.showModal();
  chosen?.();
}
