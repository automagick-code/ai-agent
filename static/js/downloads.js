// Page Computer use, Browser: what was downloaded, and everything that is known about it (core/downloads.py).
import { api, h } from "./api.js";
import { file } from "./file_links.js";
import { head } from "./opts.js";

export function downloads() {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading\u2026"));
  const one = (r) => h("details", {}, h("summary", { class: "small" }, h("b", {}, r.name), h("span", { class: "muted" }, `  ${new Date(r.at * 1000).toLocaleDateString([], { month: "short", day: "numeric" })} \u00b7 ${r.site || "not known"}${r.ran?.length ? ` \u00b7 used ${r.ran.length} times` : r.safe ? "" : " \u00b7 never run"}${r.there ? "" : " \u00b7 not there any more"}`)),
    h("pre", { class: "file-text" }, r.story), h("div", { class: "small muted" }, "Got by: ", r.how), r.there ? h("div", { class: "row small" }, file(r.path)) : "");
  api("/api/downloads").then(({ rows }) => box.replaceChildren(h("div", { class: "perm-card" }, rows.length ? rows.map(one) : h("div", { class: "muted small pad-y" }, "Nothing was downloaded yet.")))).catch((e) => box.replaceChildren(h("p", { class: "warn" }, e.message)));
  return [head("Downloads", "", "What your model got from the internet: from where, why, for which of your requests, who signed it, and whether Windows Defender found something. The files lie in the folder Downloads of their project. May it download: the switch above. May it run them: Security, Permissions, \"Run downloaded files\"."), box];
}
