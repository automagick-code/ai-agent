// ONE play/stop button, used everywhere.
// Green circle + triangle = play. Red circle + square = stop.
// Playing any model stops the running one first (the server does that), so no page needs its own Unload.
import { api, h } from "./api.js";

const SVG = "http://www.w3.org/2000/svg";
const SHAPES = { play: "M5 3.2 L13 8 L5 12.8 Z", stop: "M4.2 4.2 H11.8 V11.8 H4.2 Z" }; // on a 16 x 16 grid

function icon(kind) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", SHAPES[kind]);
  svg.append(path);
  return svg;
}

// state: "idle" | "starting" | "ready" for THIS model. Starting or ready shows stop (click = unload or cancel).
export function playButton({ state = "idle", onPlay, onStop, disabled = false, title = "" }) {
  const running = state === "starting" || state === "ready";
  const kind = running ? "stop" : "play";
  const label = title || (running ? (state === "starting" ? "Loading: click to cancel" : "Unload") : "Load this model");
  return h("button", { class: `pbtn ${kind}` + (state === "starting" ? " busy" : ""), type: "button",
    title: label, "aria-label": label, disabled, onclick: (e) => { e.stopPropagation(); (running ? onStop : onPlay)(); } }, icon(kind));
}

// Load a quant with its saved settings. The server unloads whatever is running first.
export const loadQuant = (model, quant) =>
  api("/api/load", { model_key: model.id, quant: quant.key, use_mmproj: !!quant.mmproj });
export const stopModel = () => api("/api/stop", {});
