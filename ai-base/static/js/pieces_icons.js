// Pieces page: the coloured square with a picture, one per kind of work.
import { h } from "./api.js";

const svg = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICONS = {
  find: svg('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18"/>'), files: svg('<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>'), numbers: svg('<path d="M5 20V10M12 20V4M19 20v-7"/>'),
  decide: svg('<path d="M12 21v-8M12 13 5 6M12 13l7-7M5 11V6h5M14 6h5v5"/>'), ask: svg('<path d="M4 4h16v12h-8l-5 4v-4H4z"/><path d="M12 7v3M12 13v.01"/>'),
  make: svg('<path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>'), fix: svg('<path d="M12 3v3M5 9l3 2M19 9l-3 2M4 15h4M20 15h-4"/><rect x="8" y="7" width="8" height="13" rx="4"/>'),
  write: svg('<path d="M6 3h8l5 5v13H6z"/><path d="M9 12h7M9 16h7"/>'), run: svg('<path d="M7 4v16l12-8z"/>'), setting: svg('<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'),
  each: svg('<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>'), loop: svg('<path d="M20 11a8 8 0 0 0-14-4L4 9M4 13a8 8 0 0 0 14 4l2-2M4 4v5h5M20 20v-5h-5"/>'),
  flow: svg('<rect x="4" y="3" width="16" height="6" rx="1.5"/><rect x="4" y="15" width="16" height="6" rx="1.5"/><path d="M12 9v6"/>'), tool: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>') };

export function tab(name) { const el = h("span", { class: `pz-tab i-${name}` }); el.innerHTML = ICONS[name] || ICONS.make; return el; }
