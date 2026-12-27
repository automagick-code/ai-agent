// Copy icon (two overlapping squares). A ```text block (help request) is copied without the rest.
import { h } from "./api.js";

const COPY = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg>';
const DONE = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5 9-10"/></svg>';

export function copyButton(content) {
  const block = content.match(/```text\n([\s\S]*?)\n```/);
  const button = h("button", { type: "button", class: "copy-icon", title: "Copy", "aria-label": "Copy", onclick: () => {
    navigator.clipboard.writeText(block ? block[1] : content).then(() => {
      button.innerHTML = DONE;
      setTimeout(() => (button.innerHTML = COPY), 1500);
    }, () => (button.title = "Copy failed"));
  } });
  button.innerHTML = COPY;
  return button;
}
