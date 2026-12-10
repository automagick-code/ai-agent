# Changes
- Model list: 6px row gap, 28px rows, play buttons 16px right-aligned (.ms-list .pbtn). Names formatted as "Model:Quant" with ellipsis overflow.
- preview(): dropped parts.base; shows only settings + template with space separator. Filters null/empty before replaceChildren. Hides #msCmd when both empty.
- dropdown.js: picking hides list (adds "hidden") instead of removing control; onPick still fires. Click/keydown listeners are top-level single registration — opening one closes others.
- model_list.js: star button gets "on" class when starred === c.key. CSS: 15px, flex:none, margin:0 4px 0 8px (≥8px gap to play btn). .ms-star.on uses --star (#ffc83d gold).
- settings.js slider: oninput only updates label; onchange sets --zoom and saves. No more jump while dragging.
- test_declutter fails: missing tools/declutter.py (pre-existing, unchanged).
- ui_scale: added 90–160% slider in App page; saves via POST /api/appearance; persists across restarts.
