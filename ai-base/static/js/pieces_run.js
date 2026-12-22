// Pieces page, under the workflow: its name, Run it now, Save; and the few things that are seldom needed.
import { h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, draw, nameIt, runIt, save, tell, typed } from "./pieces.js";
import { field, versionsBox } from "./pieces_parts.js";

let subject = "";

export function runBar(count) {
  const f = S.flow, wants = L.usesSubject(f.rows), wrong = "First put right what is marked above.", saved = !!f.saved && !f.dirty;
  const name = h("input", { "data-k": "name", value: f.shown ?? (f.name ? L.labelOf(f.name) : ""), maxlength: "60", placeholder: "For example: Weekly report", "aria-label": "Its name",
    oninput: (e) => { f.shown = e.target.value; f.name = L.slug(e.target.value); S.howTo = ""; typed(); } });
  const run = () => { if (count) return tell(wrong, true); if (wants && !S.asking) { S.asking = true; draw(); document.querySelector('[data-k="subject"]')?.focus(); return; } go(); };
  const go = async () => { if (wants && !subject.trim()) return document.querySelector('[data-k="subject"]')?.focus(); S.asking = false; nameIt(); await runIt(wants ? subject.trim() : ""); };
  const about = h("input", { class: "wide", "data-k": "subject", value: subject, placeholder: "For example: quiet 12 TB hard drives", "aria-label": "What is the subject this time?" });
  about.oninput = () => { subject = about.value; };
  about.onkeydown = (e) => { if (e.key === "Enter") go(); if (e.key === "Escape") { S.asking = false; draw(); } };
  return [moreBox(f), h("div", { class: "pz-foot" },
    S.asking && wants ? h("div", { class: "pz-subject" }, h("b", {}, "What is the subject this time?"), h("div", { class: "row" }, about, h("button", { type: "button", class: "btn primary", onclick: go }, "Go"), h("button", { type: "button", class: "btn", onclick: () => { S.asking = false; draw(); } }, "Cancel"))) : "",
    S.howTo && !S.asking ? h("div", { class: "pz-saved", role: "status" }, h("b", {}, `${S.howTo} `), "To start it, type this in the chat: ", h("code", {}, L.startWords(f.saved, wants ? "…" : "")), wants ? " and put your subject in place of the dots." : "") : "",
    h("div", { class: "row" }, h("label", { class: "pz-name" }, h("b", {}, "Name"), name),
      h("button", { type: "button", class: "btn primary", "data-k": "run", title: "Starts it in a new chat", onclick: run }, "▶ Run it now"),
      h("button", { type: "button", class: "btn", "data-k": "save", disabled: saved, onclick: () => (count ? tell(wrong, true) : save()) }, saved ? "Saved" : "Save"),
      count ? h("span", { class: "small pz-warn", role: "status" }, count > 1 ? `${count} steps are not ready yet` : "One step is not ready yet") : ""))];
}

function moreBox(f) {
  const short = L.shortWords(f.words);
  return h("details", { class: "pz-moreflow", open: S.headOpen || null, ontoggle: (e) => { S.headOpen = e.target.open; } }, h("summary", { class: "small muted", "data-k": "headmore" }, f.saved ? "Other names, older versions, delete" : "Other names for it"),
    h("div", { class: "perm-card" },
      f.saved && f.name !== f.saved ? h("p", { class: "small muted" }, `Saving makes a new workflow with this name; "${S.titleOf(f.saved)}" stays as it is.`) : "",
      field("Other names you may call it by", "Separate them with a comma. For example: price check, compare prices", h("input", { "data-k": "words", value: f.words, oninput: (e) => { f.words = e.target.value; typed(); } }),
        short.length ? [`Too short, use 4 letters or more: ${short.join(", ")}`] : []),
      S.versions && f.saved ? versionsBox(f.saved) : ""));
}
