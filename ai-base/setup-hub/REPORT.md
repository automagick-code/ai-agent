# Setup Hub Report

## Added
- `core/hf.py` — Hugging Face search, repo info, readme, download
- `tests/test_hf.py` — 3 tests (all pass)
- `web/api_hub.py` — 9 routes: hf/search, hf/repo, hf/readme, hf/download, hf/progress, hf/cancel, models-dir GET/POST, pick-folder
- `static/js/hub_list.js` — left column: folder picker, installed/download pills, search, model rows
- `static/js/hub_detail.js` — right column: repo info pill dropdown, readme box, progress bar
- `tests/test_hub_api.py` — 5 tests (all pass)

## Changed
- `core/app.py` — added downloader initialization
- `web/api.py` — imported api_hub routes at end
- `static/index.html` — rewrote view-models with flex layout (260px left + fill right)
- `static/js/models.js` — slimmed, delegates to hub_list/hub_detail
- `static/style.css` — added hub-layout and detail panel styles

## Guessed
- Local model display uses name + folder/source instead of HF link when source != "hub"
- Progress bar only appears in detail panel during active downloads

## BLOCKED
- None. All steps completed.

## Test result
Ran 125 tests, 125 passed (1 pre-existing ImportError in test_declutter — allowed per rules).
