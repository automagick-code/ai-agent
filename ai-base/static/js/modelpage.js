// "Find settings on the model's page": the sets found on its pages, each with where it stands. Nothing changes until Apply.
import { api, h } from "./api.js";
import { pictures } from "./modelpage_pics.js";

// url: the page the user has open in the Model hub, if any. how: "" = read the pages, "ask" = the loaded model chooses, "again" = show what is known now.
export async function readPage(quant, note, button, how = "", url = "", after = null) {
  how = how === true ? "ask" : how || "";
  note("");
  const label = button.textContent;
  button.disabled = true;
  button.textContent = how === "ask" ? "Asking the model…" : "Reading the page…";
  let r;
  try { r = await api("/api/modelpage", { quant, url, ask: how === "ask", again: how === "again" }); } catch (e) { return note(e.message); }
  finally { button.disabled = false; button.textContent = label; }
  const boxes = [];
  const again = (next) => { dialog.close(); readPage(quant, note, button, next, url, after); };
  const pics = pictures(r, quant, url, () => again("again"));
  const groups = r.configs.filter((c) => c.kind !== "info").map((c) => group(c, boxes, pics));
  const room = r.configs.find((c) => c.kind === "info");
  const live = r.pages.filter((p) => p.live).length;
  const dialog = h("dialog", { class: "dialog sug-dialog mp-dialog" }, h("h2", {}, "Settings on the model's pages"),
    h("div", { class: "muted small" }, "Read: ", r.pages.map((p, i) => [i ? ", " : "", h("a", { href: p.url, target: "_blank", rel: "noopener" }, p.repo), ` (${p.label}${p.live || !live ? "" : ", text only"})`]).flat(), "."),
    h("p", { class: "small" }, "Tick what you want. A page often has several sets, for thinking on or off, or for each graphics card. Context and memory settings are for the author's PC: the speed test finds yours."),
    r.notes.map((t) => h("p", { class: "warn small" }, t)),
    r.note ? h("p", { class: "warn" }, r.note) : "", r.why ? h("p", { class: "small" }, "The model says: " + r.why) : "",
    drafts(r.says), groups.length ? groups : h("p", {}, "No run settings are written on these pages."),
    room ? h("p", { class: "muted small" }, `The model can take ${room.settings[0].value} of context: “${room.settings[0].line.slice(0, 160)}”`) : "", pics.box,
    h("div", { class: "row end mp-end" }, h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, boxes.length ? "Cancel" : "Close"),
      boxes.length && how !== "ask" ? h("button", { class: "btn", type: "button", onclick: () => again("ask") }, "Let the loaded model choose") : "",
      boxes.length ? h("button", { class: "btn primary", type: "button", onclick: async () => {
        const items = boxes.filter((b) => b.box.checked).map((b) => b.p);
        dialog.close();
        if (!items.length) return;
        try { await api("/api/configure/apply", { quant, items }); await after?.(); note(`Applied ${items.length} settings. Load the model again to use them.`); } catch (e) { note(e.message); }
      } }, "Apply selected") : ""));
  dialog.addEventListener("close", () => { pics.end(); dialog.remove(); });
  document.body.append(dialog);
  dialog.showModal();
}

const SAYS = { none: "No separate draft model is needed", needs: "A draft model is mentioned", other: "For another program" };
function drafts(says) {
  if (!says?.length) return "";
  return h("div", { class: "card-box mp-says" }, h("b", {}, "About speculative decoding, the page says"),
    says.map((s) => h("div", { class: "small" }, h("b", {}, SAYS[s.kind] + ": "), h("span", { class: "muted" }, `“${s.line}”`))));
}

function group(c, boxes, pics) {
  const mine = [];
  const rows = c.proposals.map((p, i) => {
    const same = i && c.proposals[i - 1].why === p.why;                     // several values from one line: show it once
    const box = h("input", { type: "checkbox" });
    box.checked = p.tick;
    boxes.push({ p, box });
    mine.push(box);
    box.onchange = () => { if (box.checked) boxes.forEach((b) => { if (b.box !== box && b.p.key === p.key) b.box.checked = false; }); };   // one value per setting
    return h("label", { class: "sug-row" }, box, h("div", {}, h("b", {}, `${p.label}: ${p.shown}`), same || c.picture ? "" : h("div", { class: "muted small" }, p.why)));
  });
  const rest = c.settings.filter((s) => s.state !== "offered");
  const kind = c.kind === "benchmark" ? " · used to measure a score, not a recommendation" : "";
  const body = h("div", { class: "mp-body" }, rows,
    rest.length ? h("details", { open: !!c.picture }, h("summary", { class: "muted small" }, `Not offered (${rest.length})`), rest.map((s) => h("div", { class: "muted small" },
      `${s.flag} ${s.value ?? ""}: ${s.state}.` + (c.picture ? "" : ` “${s.line.slice(0, 200)}”`)))) : "");
  return h("div", { class: "card-box" }, h("div", { class: "mp-head" }, h("b", { title: c.title }, c.title.length > 90 ? c.title.slice(0, 88) + "…" : c.title),
      rows.length > 1 ? h("button", { class: "link", type: "button", onclick: () => mine.forEach((b) => { b.checked = true; b.onchange(); }) }, "Tick this set") : ""),
    h("div", { class: "muted small" }, `${c.page} (${c.label})${kind}` + (c.picked ? " · picked by the model" : "")),
    c.picture ? h("div", { class: "mp-pic" }, h("div", {}, h("div", { class: "warn small" }, "Read from a picture: please check"), body), pics.crop(c.picture)) : body);
}
