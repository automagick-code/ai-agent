// Pieces page, under the workflow: its name, Run it now, Save, Show me the steps; and behind "More" what a newcomer does not need.
import { api, h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, changed, current, draw, nameIt, runIt, save, tell, typed } from "./pieces.js";
import { field, slotsEditor, stepList, versionsBox } from "./pieces_parts.js";

let subject = "";

export function runBar(count) {
  const f = S.flow, wants = L.usesSubject(f.rows), wrong = count ? `First put right what is marked above (${count}).` : "";
  const name = h("input", { "data-k": "name", value: f.shown ?? L.labelOf(f.name), maxlength: "60", placeholder: "For example: Weekly report", "aria-label": "Its name",
    oninput: (e) => { f.shown = e.target.value; f.name = L.slug(e.target.value); S.howTo = ""; typed(); } });
  const run = () => { if (count) return tell(wrong, true); if (wants && !S.asking) { S.asking = true; draw(); document.querySelector('[data-k="subject"]')?.focus(); return; } go(); };
  const go = async () => { if (wants && !subject.trim()) return document.querySelector('[data-k="subject"]')?.focus(); S.asking = false; nameIt(); await runIt(wants ? subject.trim() : ""); };
  const about = h("input", { class: "wide", "data-k": "subject", value: subject, placeholder: "For example: quiet 12 TB hard drives", "aria-label": "What is the subject this time?" });
  about.oninput = () => { subject = about.value; };
  about.onkeydown = (e) => { if (e.key === "Enter") go(); if (e.key === "Escape") { S.asking = false; draw(); } };
  const steps = async () => {
    if (S.tryOut) { S.tryOut = null; return draw(); }
    if (count) return tell(wrong, true);
    try { S.tryOut = await api("/api/pieces/dry", { card: current(), message: wants ? subject.trim() || "the subject" : "" }); } catch (e) { return tell(e.message, true); }
    draw();
    document.querySelector(".pz-try")?.scrollIntoView({ block: "nearest" });
  };
  const saved = !!f.saved && !f.dirty;
  return [S.tryOut?.steps ? h("div", { class: "perm-card pz-try" }, h("h2", {}, "This is what will happen"), stepList(S.tryOut.steps)) : "", moreBox(f),
    h("div", { class: "pz-foot" },
      S.asking && wants ? h("div", { class: "pz-subject" }, h("b", {}, "What is the subject this time?"), h("div", { class: "row" }, about, h("button", { type: "button", class: "btn primary", onclick: go }, "Go"), h("button", { type: "button", class: "btn", onclick: () => { S.asking = false; draw(); } }, "Cancel"))) : "",
      S.howTo && !S.asking ? h("div", { class: "pz-saved", role: "status" }, h("b", {}, `${S.howTo} `), "To start it, type this in the chat: ", h("code", {}, L.startWords(f.saved, wants ? "…" : "")), wants ? " and put your subject in place of the dots." : "") : "",
      h("div", { class: "row" }, h("label", { class: "pz-name" }, h("b", {}, "Name"), name),
        h("button", { type: "button", class: "btn primary", "data-k": "run", onclick: run }, "▶ Run it now"),
        h("button", { type: "button", class: "btn", "data-k": "save", disabled: saved, onclick: () => (count ? tell(wrong, true) : save()) }, saved ? "Saved" : "Save"),
        h("button", { type: "button", class: "btn", "data-k": "try", "aria-expanded": String(!!S.tryOut), onclick: steps }, S.tryOut ? "Hide the steps" : "Show me the steps"),
        count ? h("span", { class: "small pz-warn", role: "status" }, count > 1 ? `${count} things to put right above` : "One thing to put right above") : ""))];
}

function moreBox(flow) {
  const short = L.shortWords(flow.words);
  return h("details", { class: "pz-moreflow", open: S.headOpen || null, ontoggle: (e) => { S.headOpen = e.target.open; } }, h("summary", { class: "small muted", "data-k": "headmore" }, "More about this workflow"),
    h("div", { class: "perm-card" },
      flow.saved && flow.name !== flow.saved ? h("p", { class: "small muted" }, `Saving makes a new workflow with this name; "${L.labelOf(flow.saved)}" stays as it is.`) : "",
      field("What it does, in one line", "Leave it empty and the app writes it.", h("input", { "data-k": "about", value: flow.about, maxlength: "300", placeholder: L.aboutOf(flow.rows), oninput: (e) => { flow.about = e.target.value; typed(); } })),
      field("Other names you may call it by", "Separate them with a comma. For example: price check, compare prices", h("input", { "data-k": "words", value: flow.words, oninput: (e) => { flow.words = e.target.value; typed(); } }),
        short.length ? [`Too short, use 4 letters or more: ${short.join(", ")}`] : []),
      slotsEditor(flow.given, "Things it must be given", "Only for a workflow that is used inside another one and needs a file or so from it. Your subject always comes along.",
        (given, was, name) => { flow.given = given; if (was && name) flow.rows = L.renameBlank(flow.rows, was, name); changed(); }),
      S.versions && flow.saved ? versionsBox(flow.saved) : ""));
}
