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
- `tests/test_model_config.py` (175 lines) — new: 10 tests covering app values, quant overrides, two quants staying separate, clear-back-to-default, custom scope. All pass.
