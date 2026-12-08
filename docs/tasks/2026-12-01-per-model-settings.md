# Task: Per-Model Settings with 2-Layer Config System

## Status
IN PROGRESS — Backend and frontend implemented, needs testing

## Summary
Replace the current global settings system with a per-model config that uses only 2 layers:
1. **Spec defaults** (from `settings_spec.json`) + GGUF metadata when model is profiled
2. **Per-model overrides** (saved to JSON file per model)

No tracking of "current/saved/llama" values — just default vs user override.

## Current Problems (RESOLVED)
- ✅ Settings now always visible, no server dependency for display
- ✅ 2-layer system: spec defaults + per-model overrides
- ✅ Save button compares current vs spec defaults
- ✅ Only changed flags saved to config file
- ✅ Comments/notes field per setting

## Architecture Implemented

### Frontend (app.js)
1. **`loadSpecData()`** — Loads `/settings_spec.json` on page init, populates all screens
2. **`renderAllSpecScreens()`** — Called when entering Settings page, renders all settings from spec
3. **`renderSpecScreen(screen, query, body, status)`** — Renders individual settings:
   - Shows flag name, description, type, default value
   - Shows current override (from `serverOptionsDraft`)
   - Boolean toggles with "Set this value" checkbox
   - Text/number inputs with enable/disable toggle
   - Notes/comments field per setting (stored in localStorage)
4. **`saveConfig('settings')`** — Compares each value against spec defaults:
   - Only saves values that differ from defaults
   - Shows alert if no changes detected
   - Sends only changed values to backend

### Backend (gui.py)
1. **`state()`** — Merges per-model config into state response
2. **`save_settings()`** — Validates server_options against live capabilities or spec JSON fallback
3. **`start()`** — Uses same validation logic when building server command
4. **`preview_command()`** — Same validation for dry-run preview
5. **`/api/model-config` endpoint** — Loads per-model config by model name
6. **Per-model config methods**: `load_model_config()`, `save_model_config()`, `delete_model_config()`

### Config File Structure (`config/model_configs/{model_name}.json`)
```json
{
  "context_size": 8192,
  "gpu_layers": 35,
  "max_tokens": 4096,
  "server_options": {
    "--log-format": "json",
    "--mlock": true
  }
}
```
- File auto-deleted when all values revert to defaults (empty override set)
- Atomic writes using temp file + replace

## Files Modified
1. `gui.py` — Per-model config storage, spec fallback validation, state merging
2. `static/app.js` — Fixed renderSpecScreen, save logic with default comparison, always-visible settings

## Remaining Work
- [ ] Test: Verify settings persist per-model and load correctly
- [ ] Test: Verify save button grayed-out state when no changes
- [ ] Test: Verify config file auto-deleted when all values revert to defaults
- [ ] Future: Connect GGUF metadata loading as default source (replaces spec JSON)
