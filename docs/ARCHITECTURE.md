# Architecture and runtime behavior

Updated 2026-11-29. This describes the implemented baseline, not future agent features.

### Static app shell (`static/`)

The app shell is split into three small, independently editable files served by the HTTP server:

- `static/index.html` — markup; loads the assets via `<link rel="stylesheet" href="/static/style.css">` and `<script src="/static/app.js">`. No inline `<style>`/`<script>` remains.
- `static/style.css` — styles.
- `static/app.js` — UI logic.

`gui.py` serves `GET /` from `static/index.html` and `GET /static/<file>` from the matching asset with correct content types (`text/html`, `text/css`, `application/javascript`). Both bind to loopback.

## Components and launch flow

1. The user double-clicks `run.bat`.
2. `run.bat` changes the working directory to the project root and launches `python3152/pythonw.exe gui.py`. `pythonw.exe` suppresses a Python console window.
3. `gui.py` starts a standard-library `ThreadingHTTPServer` bound to `127.0.0.1` on an operating-system-selected port. It serves the app shell (now from separate static files under `static/`) and JSON endpoints.
4. The app locates Microsoft Edge or Google Chrome and starts it with `--app=http://127.0.0.1:<port>/`. This presents the app as a standalone browser-backed window with Windows' native window controls. If no supported browser is found, it falls back to the default browser.
5. The shell contains a left chat sidebar, local chat history, integrated conversation view, and a settings workspace. **Model & server** contains model selection/profile, launch settings, and capacity estimation; Appearance and General remain separate prepared sections. Chat history currently lives in the browser's local storage/profile.
6. On first use, the shell appears and the setup wizard opens over it in the same window. It writes per-computer settings to `config/ui_settings.json`, which is ignored by Git. Static defaults are read from `config/config.json`. Completing setup starts the configured model.
7. On subsequent launches, saved configuration is detected and the model server starts automatically. The app chooses an unused loopback port and starts its configured `llama-server.exe` as a child process. It passes the GGUF path, loopback host/port, context size, GPU layer count, maximum generation count, `--reasoning on`, and `--reasoning-format deepseek`. Model output goes to `logs/llama-server.log`.
8. The compact model picker and expandable sparkle effort control live in the chat composer. Changing model selection restarts the app-owned server. Effort maps to per-request `thinking_budget_tokens`: Off 0, Low 256, Medium 1024, High 2048. The configured `--n-predict`/request `max_tokens` remains the total generation ceiling, so reasoning is budgeted separately and the model can continue to a final answer.
9. Integrated chat sends messages to the app's `POST /api/chat` endpoint. Python streams llama.cpp's OpenAI-compatible `POST /v1/chat/completions` Server-Sent Events on loopback and relays separate `reasoning_content` and `content` deltas to the browser. The UI shows reasoning as it arrives and displays the final answer separately. The Settings page can change the server's total response token limit.
10. Clicking the gateway status/address calls `GET /api/diagnostics`; clicking it again collapses the details. The gateway display uses a pointer cursor to show that it is interactive. It makes an actual `/health` request with a three-second timeout and displays the local URL/port, process ID, model, executable, log path, and recent server output. Startup readiness still uses `/health` polling with a 180-second deadline.
11. Closing the app window sends a best-effort browser beacon to the launcher. The launcher then shuts down and its cleanup stops the child server. The in-app Quit command follows the same cleanup path. The app does not manage any server process it did not create.
12. **Settings → Model & server** combines model metadata, launch settings, server-option catalog, and capacity controls. Its explicit, read-only inventory and fit report runs through `resource_report.py`. It parses GGUF headers/metadata and tensor descriptors without reading weight payloads, queries Windows RAM/disk and NVIDIA/runtime information, and invokes the bundled `llama-fit-params.exe` for estimates. On this one-GPU machine, the fit-target reserve is increased by the positive difference between llama.cpp and NVIDIA free-VRAM reports to conservatively account for shared use. This is disclosed as a reconciliation heuristic, not process attribution. The report does not start the model server or generate tokens and remains estimate-only/low-confidence until measured loads validate it. `main.py --report-resources` exposes the same service to CLI text/JSON output.

## Settings and command-line mapping

| UI setting | llama.cpp argument / behavior |
|---|---|
| Model folder and selected GGUF | Absolute path supplied as `--model` |
| Context size | `--ctx-size` |
| CUDA GPU layers | `--n-gpu-layers` (`0` means CPU-only; a high value asks llama.cpp to offload available layers) |
| Maximum response tokens | `--n-predict`; request `max_tokens` |
| Chat effort | Request `thinking_budget_tokens`: Off 0, Low 256, Medium 1024, High 2048; effort also sets `reasoning_effort` where supported by the model template |
| Reasoning output | `--reasoning on` and `--reasoning-format deepseek`; stream `reasoning_content` separately from final `content` |
| Server binding | `--host 127.0.0.1` and the selected free port |

Additional catalog overrides are validated in `server_capabilities.py` and appended as separate argv elements. App-managed base options cannot be overridden through the catalog, preventing duplicate flags. The side-effect-free `POST /api/command-preview` shows the exact current command. The exact argument construction is in `build_server_command()`, `LocalRuntime.start()`, and `_chat_request()` in `gui.py`; keep this table in sync if it changes. Per-request reasoning budgets require a server build that recognizes `thinking_budget_tokens`; the bundled build's help and matching llama.cpp server documentation were checked for reasoning controls.

## Local HTTP endpoints

The launcher server binds only to loopback and implements:

- `GET /`: serves `static/index.html`, which loads `static/style.css` and `static/app.js` via `<link>`/`<script src>`. `GET /static/<file>` serves the other assets with correct content types; `GET /` no longer embeds the HTML/CSS/JS inline.
- `GET /api/state`: current launcher and server status.
- `GET /api/diagnostics`: performs a health check and returns server/process/log details.
- `GET /api/model-profile?name=<gguf>&model_dir=<path>`: returns the discovered model's cached GGUF header profile; it does not read tensor weights or launch inference.
- `GET /api/server-options?server_path=<exe>`: captures/caches the configured binary's version and `--help`, then returns the parsed complete option catalog and raw help. It runs only the short `--version`/`--help` inspection commands; Windows helper console windows are suppressed.
- `GET /api/resource-report?goal=<id>&reserve_percent=<0..50>`: builds the explicit read-only hardware/model/fit report; currently launches multiple hidden fit-helper probes per discovered model and may take several seconds. Missing visible values are labeled “Unavailable.”
- `POST /api/command-preview`: validates current form values and returns the exact generated launch command without saving settings, starting a server, or loading a model.
- `POST /api/settings`: validates and saves wizard/settings values.
- `POST /api/scan-models`: lists `.gguf` files and reads/caches header profiles for newly discovered or changed files in the selected directory.
- `POST /api/start`: starts the app-owned server child process.
- `POST /api/model`: updates the selected GGUF and restarts the owned server.
- `POST /api/chat`: validates conversation messages and streams a chat completion from the owned server, including separate reasoning and final content events.
- `POST /api/stop`: stops that child process asynchronously.
- `POST /api/quit`: requests launcher server shutdown.
- `POST /api/window-closed`: handles the browser window's best-effort close beacon and requests launcher shutdown.

The server uses an ephemeral launcher port and a separately chosen model server port. Both bind to loopback. Do not change these to public interfaces without adding an explicit security design.

## Process and error handling

- Python keeps the child `Popen` object and polls its state. Startup readiness is determined by the local server health/status checks in `gui.py`.
- Standard output and error from llama-server are redirected to `logs/llama-server.log`; the UI displays a short log tail after errors.
- The launcher registers an `atexit` stop handler and also stops the child in the HTTP server's `finally` block.
- Settings are saved atomically through a temporary file followed by rename.
- The local app assumes a trusted single-user desktop. It has no authentication, multi-user isolation, or remote access support.

## Current limits

- The app is a local web UI presented in a browser app window, not a compiled native Win32/Electron window. Windows supplies the native minimize, maximize, and close controls.
- Chat history is stored in the browser profile's local storage, not in project files. It is not synchronized or backed up by the app.
- The chat endpoint streams model output and applies a per-request reasoning budget. The UI aborts a response after three minutes. There is no dedicated generation-cancel button yet.
- The model picker changes one GGUF at a time; the app still owns a single foreground server. Worker-agent server scheduling is future work.
- The Python app does not yet implement agent planning, tool execution, project management, or permission prompts for tools.
- There is no model download manager. The wizard scans files already present in the chosen directory.
- The model profile cache in ignored `config/model_profiles.json` is keyed by canonical path, file size, modification timestamp, and parser version. The selected-model view currently displays known metadata fields and the full metadata key/type/count index; full-value preservation and validation against upstream `gguf-py` remain future work.
- The option catalog is cached in ignored `config/server_capabilities.json` by executable path/size/mtime plus catalog schema version. The UI displays all parsed flags in searchable categories with help, defaults, explicit choices/ranges, environment variables, action-only classification, and restart notes. Typed draft overrides are validated against the exact binary and included in a safe command preview.
- Budget-driven profile auto-adjustment, explicit model/backend dependency rules, visible progress while fit helpers run, CLI parity for option overrides, and last-known-good restart rollback are not implemented.
- A browser app window may use the same Edge/Chrome profile as normal browsing; its window appearance and profile behavior depend on browser configuration. Closing the browser window requests shutdown through `sendBeacon`; abrupt process termination can bypass this notification.
