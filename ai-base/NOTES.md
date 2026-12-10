# Task 1 — New Command Builder

## Changed files
- `core/server.py` — `build_command(prefix, model_path, port, layers, mmproj, args)` now takes layers dict and deduplicates base flags (--host, --port, --ctx-size, --gpu-layers) against custom *args*. `start()` accepts new `args: list[str]` param alongside legacy ctx/gpu_layers/extra_args for backward compat. Log line uses `command.preview(cmd)`.
- `tests/test_server.py` — Updated `BuildCommandTests` for new signature; added `test_args_dedup` and `test_no_layers_empty_values`.

## Key behavior
- Base flags added only if not already in *args* (dedup).
- Legacy callers still pass ctx/gpu_layers as positional args → wrapped as one layer.
- If caller sets `--port` in *args*, that port is used for health check and status.

# Task 2 — Per-quant settings (save settings per quant)

## Changed files
- `core/model_config.py` (97 lines) — new: `ModelConfig` class backed by `JsonStore(config/model_settings.json)` with scopes `app`, `quants`, `custom`. Functions: `layers(quant_key)`, `set_value(scope, id, value)`, `clear_value(scope, id)`. Validation via `resolve.clean`.
- `web/api.py` (219 lines) — added 5 routes: `GET /api/config/catalog`, `GET /api/config/values?quant=...`, `POST /api/config/value`, `POST /api/config/clear`, `GET /api/config/preview?quant=...`.
|- `tests/test_model_config.py` (175 lines) — new: 10 tests covering app values, quant overrides, two quants staying separate, clear-back-to-default, custom scope. All pass.

# Task 3 — Model Settings page (Context group only)

## Changed files
- `static/index.html` — Added "Model Settings" nav button and view section.
- `static/js/app.js` — Imported model_settings module, registered as "model-settings" view.
- `static/style.css` — Added .ms-* CSS classes for page layout and controls.
- `static/js/model_settings.js` (216 lines) — new: Model Settings page with selectors, row rendering, override pattern, all control types.
- `web/api.py` (250 lines) — fixed `_resolve`→`resolve` NameError; fixed quants scope in set_value/clear_value/get_values to properly handle per-quant data with `quant` body param; fixed unhashable `{}` dict key crash.
- `core/model_config.py` (105 lines) — enhanced `reset_config_for_test()` to clear store file between tests.
- `tests/test_model_settings_http.py` (143 lines) — new: 7 HTTP integration tests for config endpoints.

## Key behavior
- Settings saved per-quant via model's quant key (e.g. `unsloth/Demo-7B-GGUF::Q4_K_M`).
- App-level settings apply to all models/quant; quant-level override wins in resolve order.
- Context group (6 settings: ctx_size, batch_size, ubatch_size, kv_cache_type, keep, cache_prompt) shown by default.

# Task 4 — Load bar (inline, replaces dialog)

## Changed files
- `core/server.py` (179 lines) — `start()` signature: `start(model_path, layers=None, mmproj=None, custom_args="", key=None, label=None, args=None)`. Removed legacy ctx/gpu_layers positional args. Extracts ctx/ngl from layers list for status display.
- `web/api.py` (256 lines) — `/api/load` reads per-quant layers via `model_config.layers(quant_key)` + optional custom text; accepts model_key as model id or full quant key (`::`); saves last_loads entry per quant. find_quant now also matches by model id.
- `core/model_config.py` (108 lines) — exposed `model_config = get_config()` public alias for direct import by web/api.py.
- `core/app.py` (72 lines) — `find_quant()` enhanced to match by model id when key lacks `::`.
- `static/index.html` (120 lines) — replaced `<dialog id="loadDialog">` with inline `<div id="loadBar" class="load-bar">` containing model/quant `<select>`, Preview/Load/Stop buttons, warnings list, command preview textarea, custom args textarea.
- `static/style.css` (131 lines) — added CSS for `.load-bar`, `.load-row`, `.cmd-preview`, `#lbCustom`.
- `static/js/models.js` (178 lines) — rewritten: load bar controls (model/quant selectors, preview/load/stop buttons), custom args saved per quant via `/api/config/value`, button state management based on server state.

## Tests updated
- `tests/test_server.py` (131 lines) — all `srv.start()` calls use new `layers=[("name", dict)]` signature; added `test_start_with_layers_list`.
- `tests/test_http.py` (131 lines) — `test_load_chat_stop_flow` uses new `/api/load` params (`quant` instead of `ctx`/`gpu_layers`).

All 78 tests pass (1 pre-existing import error in test_declutter, unrelated).

# Task 5 — CSS Centralization & Size Reduction

- Base font → 12px (`--fs-base`), small → 10.5px (`--fs-small`); `.btn` pills (`border-radius: 99px`).
- `.badge` height: 17px; `.ms-row` height: 25px.
- Value vars in `:root`: `--v-set`, `--v-template`, `--v-gguf`/bg/border, `--v-llama`.
- 89 tests pass (same 1 expected error in test_declutter).

# Task 6 — Star Route & MoE Expert Count Tests

- Created `tests/test_star.py` with 3 tests: star set/clear, unknown key → 404, MoE expert_count.
- `test_star_sets_and_clears`: POST /api/star sets starred; re-posting same key clears it. GET /api/models reflects change.
- `test_unknown_key_returns_404`: POST /api/star with nonexistent quant returns HTTP 404.
- `test_moe_expert_count`: make_gguf(experts=48) → info.experts == 48 in GET /api/models response.
- All 98 tests pass (1 expected error: test_declutter import).
