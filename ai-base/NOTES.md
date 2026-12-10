# Changes
- model_list.js: metadata block (.ms-meta, 10.5px muted) under selected row — arch/MoE/vision, size/layers/experts, max context.
- #msCollapse toggle persists via app settings (POST /api/appearance → list_collapsed), restored on page load from GET /api/settings. Removed localStorage.
- index.html: "Terminal command" heading moved above #msLaunch box; styled like .ms-group h2 (accent color, uppercase), 10px/4px margins.
- Collapsed: `#msDefault { font-size:0; justify-content:center; padding:0 }` so only "D" shows via ::after; `#msItems { display:flex; flex-direction:column; gap:6px }`.
- model_settings.js: removed SHOWN filter — all catalog groups now render in /api/config/catalog order.
- setting_row.js "i" popup adds "Others:" line listing template/file/llama.cpp sources with values different from the one in use, joined by " · ".
- settingRow() signature changed: added `v` and `modelInfo` params (passed from model_settings.js draw()).
- test_declutter fails due to missing `declutter` import — known issue.
- HW bar: added `<div id="hwBar" class="hwbar">` at top of `.app` grid with placeholder GPU/CPU/RAM text (muted 10.5px, bottom border). `.app` is now a 2-row grid; sidebar width stays `--side-w`. No real data wired yet.

