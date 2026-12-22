// The pictures of a model's page: shown, and read by a model that can see, only after a click. Used by modelpage.js.
import { api, h } from "./api.js";

const kept = new Map();                // name -> data address
async function fill(img, name) {
  try {
    if (!kept.has(name)) kept.set(name, "data:image/png;base64," + (await api("/api/modelpage/picture?name=" + encodeURIComponent(name))).data);
    img.src = kept.get(name);
  } catch { img.alt = "The picture is gone. Read the page again."; }
}

// {box: the part of the dialog, crop(name): a picture that opens large, end(): stop asking}. done() is called when new values are there.
export function pictures(r, quant, url, done) {
  let timer = null, ended = false;
  if (!r.pictures?.length) return { box: "", crop: () => "", end: () => {} };
  const by = Object.fromEntries(r.pictures.map((p) => [p.name, p]));
  const crop = (name) => {
    const img = h("img", { class: "mp-crop", alt: by[name]?.alt || by[name]?.heading || "picture from the page", title: "Click for the full size" });
    fill(img, name);
    img.onclick = (e) => { e.preventDefault(); const big = h("dialog", { class: "dialog mp-big", onclick: () => big.close() }, h("img", { src: img.src, alt: img.alt })); big.addEventListener("close", () => big.remove()); document.body.append(big); big.showModal(); };
    return img;
  };
  const line = h("div", { class: "small mp-line" });
  const seen = h("div", { class: "mp-strip" }, r.pictures.map((p) => h("figure", { "data-name": p.name }, crop(p.name), h("figcaption", { class: "muted small" }, p.alt || p.heading || "picture"))));
  const n = r.pictures.length, many = n > 1 ? `these ${n} pictures` : "this picture";
  const box = h("div", { class: "card-box" }, h("b", {}, "Pictures on these pages that may hold settings"), seen, line);

  const start = async (reader) => {
    try { await api("/api/modelpage/pictures", { quant, url, reader }); watch(true); } catch (e) { line.replaceChildren(h("span", { class: "warn" }, e.message)); }
  };
  const ask = () => {
    const w = r.readers || { now: "", others: [], loaded: "" };
    if (w.now) return line.replaceChildren(h("button", { class: "btn", type: "button", onclick: () => start("") }, `Let ${w.now} read ${many}`));
    if (!w.others.length) return line.replaceChildren(h("span", { class: "muted" }, "No model on this PC can see pictures (it needs an mmproj file), so please look at them yourself."));
    const pick = h("select", {}, w.others.map((o) => h("option", { value: o.key }, `${o.name} (${o.gb} GB)`)));
    line.replaceChildren(h("div", {}, w.loaded ? `The loaded model (${w.loaded}) cannot see pictures. This one can:` : "No model is loaded. This one can see pictures:"),
      h("div", { class: "row" }, w.others.length > 1 ? pick : h("b", {}, `${w.others[0].name} (${w.others[0].gb} GB)`),
        h("button", { class: "btn", type: "button", onclick: () => start(w.others.length > 1 ? pick.value : w.others[0].key) }, `Load it and read ${many}`)),
      h("div", { class: "muted" }, w.loaded ? "Your model is unloaded for that and loaded again afterwards. Do not chat meanwhile." : "It is unloaded again afterwards."));
  };
  const results = (st) => {
    for (const p of st.read) {
      const fig = [...seen.children].find((f) => f.dataset.name === p.name);
      fig?.querySelector(".mp-said")?.remove();
      fig?.append(h("div", { class: "small mp-said " + (p.problem ? "warn" : "muted") }, p.problem || (p.found ? `${p.found} set${p.found > 1 ? "s" : ""} found, shown above` : "No settings in it")));
    }
  };
  async function watch(mine) {
    if (ended) return;
    let st;
    try { st = await api("/api/modelpage/pictures"); } catch { timer = setTimeout(() => watch(mine), 1500); return; }
    results(st);
    if (st.running) {
      line.replaceChildren(h("span", {}, st.text + "… "), h("button", { class: "btn small", type: "button", onclick: () => api("/api/modelpage/pictures/stop", {}).catch(() => {}) }, "Stop"));
      timer = setTimeout(() => watch(true), 700);
    } else if (mine && !st.error) done();
    else { ask(); if (mine && st.error) line.prepend(h("div", { class: "warn" }, st.error)); }
  }
  watch(false);
  return { box, crop, end: () => { ended = true; clearTimeout(timer); } };
}
