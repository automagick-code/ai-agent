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
