// "Find settings on the model's page": the sets found on its pages, each with where it stands. Nothing changes until Apply.
import { api, h } from "./api.js";
import { pictures } from "./modelpage_pics.js";
import { info, toggle } from "./opts.js";

const KEY = "page-parents", leaf = (repo) => repo.split("/").pop(), link = (url, text) => h("a", { href: url, target: "_blank", rel: "noopener" }, text);
const withParents = () => { try { return localStorage.getItem(KEY) !== "no"; } catch { return true; } };
/** The switch beside the button "Find settings on the model's page". It counts for every button that reads a model's page. */
export const parentSwitch = () => h("span", { class: "mp-parents small" }, toggle(withParents(), (on) => { try { localStorage.setItem(KEY, on ? "yes" : "no"); } catch { /* until the page is closed */ } }, "Also look at the model it is built on"),
  "Also look at the model it is built on", info("Many a model has hardly any description and is built on another one. Then the settings of that parent model are shown too, up to the makers' own page. What the model's own page says always wins. "
    + "What belongs to the parent's file, such as memory and draft helper, is not carried over."));

// url: the page the user has open in the Model hub, if any. how: "" = read the pages, "ask" = the loaded model chooses, "again" = show what is known now.
export async function readPage(quant, note, button, how = "", url = "", after = null) {
  how = how === true ? "ask" : how || "";
  note("");
  const label = button.textContent;
  button.disabled = true;
  button.textContent = how === "ask" ? "Asking the model…" : "Reading the page…";
  let r;
  try { r = await api("/api/modelpage", { quant, url, ask: how === "ask", again: how === "again", parents: withParents() }); } catch (e) { return note(e.message); }
  finally { button.disabled = false; button.textContent = label; }
  const boxes = [];
  const again = (next) => { dialog.close(); readPage(quant, note, button, next, url, after); };
  const pics = pictures(r, quant, url, () => again("again"));
  const groups = r.configs.filter((c) => c.kind !== "info").map((c) => group(c, boxes, pics));
  const room = r.configs.find((c) => c.kind === "info");
  const live = r.pages.filter((p) => p.live).length;
  const dialog = h("dialog", { class: "dialog sug-dialog mp-dialog" }, h("h2", {}, "Settings on the model's pages"),
    r.pages.length ? h("div", { class: "muted small" }, "Read: ", r.pages.map((p, i) => [i ? ", " : "", link(p.url, p.repo), ` (${p.parent ? (p.parent.same ? "the original of your file, " : "parent model, ") : ""}${p.label}${p.live || !live ? "" : ", text only"})`]).flat(), ".") : "",
    r.missed.length ? h("div", { class: "muted small" }, "Could not be read: ", r.missed.map((m, i) => [i ? ", " : "", link(m.url, m.repo), ` (${m.why.replace(/\.$/, "")})`]).flat(), ".") : "",
    guess(r.pages), !groups.length ? "" : h("p", { class: "small" }, "Tick what you want. A page often has several sets, for thinking on or off, or for each graphics card. Context and memory settings are for the author's PC: the speed test finds yours."),
    r.notes.map((t) => h("p", { class: "warn small" }, t)),
    r.note ? h("p", { class: "warn" }, r.note) : "", r.why ? h("p", { class: "small" }, "The model says: " + r.why) : "",
    drafts(r.says), groups.length ? groups : h("p", {}, "No run settings were found. Looked at: ", [...r.pages, ...r.missed].map((p, i) => [i ? ", " : "", link(p.url, p.repo)]).flat(), "."),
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

/** Parents that are not certain: a merge has several, or only a link in the description points there. */
function guess(pages) {
  const some = [...new Map(pages.filter((p) => p.parent && !p.parent.sure).map((p) => [p.parent.repo, p.parent])).values()];
  return some.length ? h("p", { class: "warn small" }, "Not certain that this model is built on ", some.map((p, i) => [i ? ", " : "", link(p.url, leaf(p.repo))]).flat(), ": the page names several models, or only links to one.") : "";
}

const plain = (flag) => flag.replace(/^-+/, "").replace(/^temp$/, "temperature").replaceAll("-", " ");
/** One short line: where the nearer page wins over this parent. */
function beaten(c) {
  const lost = c.settings.filter((s) => s.beaten && !s.beaten.same);
  return lost.length ? h("div", { class: "small mp-beaten" }, lost.map((s, i) => `${i ? "; " : ""}${plain(s.flag)} ${s.beaten.value} from ${s.beaten.own ? "the model's own page" : leaf(s.beaten.page)}, not ${s.value ?? "on"}`), ".") : "";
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
  const others = (c.others || []).map((p) => {                            // not recommended, his choice all the same (12-27 21:12)
    const box = h("input", { type: "checkbox" });
    boxes.push({ p, box });
    box.onchange = () => { if (box.checked) boxes.forEach((b) => { if (b.box !== box && b.p.key === p.key) b.box.checked = false; }); };
    return h("label", { class: "sug-row" }, box, h("div", {}, h("b", {}, `${p.label}: ${p.shown}`), h("div", { class: "muted small" }, `${p.reason[0].toUpperCase()}${p.reason.slice(1)}.${c.picture ? "" : ` ${p.why}`}`)));
  });
  const rest = c.settings.filter((s) => s.state !== "offered" && !s.box && !(s.beaten && !s.beaten.same));
  const kind = c.kind === "benchmark" ? " · used to measure a score, not a recommendation" : "";
  const body = h("div", { class: "mp-body" }, rows, others.length ? h("div", { class: "muted small mp-other" }, "Not recommended, but you can tick them") : "", others, beaten(c),
    rest.length ? h("details", { open: !!c.picture }, h("summary", { class: "muted small" }, `Can not be set (${rest.length})`), rest.map((s) => h("div", { class: "muted small" },
      `${s.flag} ${s.value ?? ""}: ${s.state}.` + (c.picture ? "" : ` “${s.line.slice(0, 200)}”`)))) : "");
  return h("div", { class: "card-box" }, h("div", { class: "mp-head" }, h("b", { title: c.title }, c.title.length > 90 ? c.title.slice(0, 88) + "…" : c.title),
      rows.length > 1 ? h("button", { class: "link", type: "button", onclick: () => mine.forEach((b) => { b.checked = true; b.onchange(); }) }, "Tick this set") : ""),
    h("div", { class: "muted small" }, c.parent ? [c.parent.same ? "From the original of your file, " : "From the parent model ", link(c.parent.url, leaf(c.parent.repo)), c.page === c.parent.repo ? "" : ` (${c.page})`, c.parent.sure ? "" : ", not certain", kind] : `${c.page} (${c.label})${kind}` + (c.picked ? " · picked by the model" : "")),
    c.guide ? h("div", { class: c.guide.clear ? "muted small" : "warn small" }, `${c.guide.clear ? "Counts for your model" : "Not clearly for your model, so nothing of it is offered"}: ${c.guide.why}.${c.guide.date ? ` The guide is of ${c.guide.date}.` : " The guide has no date."}`) : "",
    c.picture ? h("div", { class: "mp-pic" }, h("div", {}, h("div", { class: "warn small" }, "Read from a picture: please check"), body), pics.crop(c.picture)) : body);
}
