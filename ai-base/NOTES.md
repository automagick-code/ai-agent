# Changes
- Model list: 6px row gap, 28px rows, play buttons 16px right-aligned (.ms-list .pbtn). Names formatted as "Model:Quant" with ellipsis overflow.
- preview(): dropped parts.base; shows only settings + template with space separator. Filters null/empty before replaceChildren. Hides #msCmd when both empty.
- test_declutter still fails (missing tools/declutter.py — pre-existing, unchanged).
- ui_scale: added 90–160% slider in App page; saves via POST /api/appearance; persists across restarts.
