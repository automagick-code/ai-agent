# File audit

Audit date: 2026-11-26. This is a disposition map, not a security review or proof that legacy code is safe.

## Active application files

| Path | Purpose / status |
|---|---|
| `run.bat` | User-facing launcher; starts bundled Python without a console. |
| `gui.py` | Active local UI server, wizard/settings, browser launch, and child llama-server lifecycle. Main active application source. |
| `main.py` | Launches the GUI by default and provides the narrow read-only resource-report CLI; `run.bat` currently calls `gui.py` directly. |
| `resource_report.py` | Dependency-free GGUF metadata, hardware/runtime inventory, fit-estimate service shared by the GUI and report CLI. |
| `model_profiles.py` | Dependency-free model discovery cache; reads GGUF header metadata once per file identity and exposes a compact model-list summary plus the selected cached profile. |
| `server_capabilities.py` | Dependency-free, version-specific `llama-server --help` parser and executable capability cache; extracts all option aliases, categories, explicit defaults/choices/ranges, environment variables, and action-only flags. |
| `config/config.json` | Minimal, tracked default values read by the launcher. |
| `config/ui_settings.json` | Created at runtime; machine-specific and ignored. |
| `install_llama_runtime.ps1` | Downloads the pinned official CUDA llama.cpp release with hash and archive-path checks. |
| `tests/test_local_chat.py`, `tests/test_model_profiles.py`, `tests/test_resource_report.py`, `tests/test_server_capabilities.py` | Standard-library no-inference regression tests for chat, GGUF metadata/profile caching, llama.cpp option parsing/caching, fit parsing, report composition, CLI JSON, and GUI endpoints. |
| `Models/README.md` | Explains where to place local model files. |
| `README.md`, `PROJECT_STATUS.md`, `AGENTS.md` | Current entry-point documentation and future-agent instructions. |
| `docs/*.md` | Architecture, project brief, roadmap, decisions, development and audit record. |

## Intentionally local, not Git source

Portable Python (`python3152/`), model weights (`Models/*.gguf`), llama.cpp runtime binaries/DLLs (`runtime/llama.cpp/`), local setup (`config/ui_settings.json`), generated model profile/capability caches (`config/model_profiles.json`, `config/server_capabilities.json`), logs (`logs/`), and owner notes (`USER`) remain in place and are ignored by Git. This is expected, not junk.

## Archived legacy material

`archive/legacy-agent/` contains older code/config that is not imported by the active GUI path. It is retained for recovery and future review. In particular, `tools.py` contains local file and shell-oriented capabilities; do not activate it without a permissions and safety review.

`docs/archive/legacy-plans/` contains old generated plans/status writeups. They describe ambitions and intermediate attempts. They are historical references, not current implementation instructions.

## Removed generated or misleading files

- Root file `nul` contained only a stale error message (`ERROR: The process "python3.exe" not found.`), not a required Windows device. Removed as generated junk.
- Root `get-pip.py` was a 2.4 MB bootstrap script. The bundled portable Python already contains pip; this script was unused and is not needed by the standard-library GUI. Removed.
- Root `__pycache__/` contained generated Python bytecode. Removed; it is regenerated automatically.
- `uninstall.bat` referenced old `python` and `venv` directory names and does not match the current `python3152` layout. Archived instead of run or discarded.
- Old `requirements.txt`, if present, is archived with the legacy code; the active launcher has no pip dependencies.

## Audit limits

This audit established active imports and tracked the app's launch flow, but did not deeply validate every archived module, model file, binary DLL, or historical claim. Archived code should be treated as untrusted/unfinished until reviewed. No model inference was run for this audit.
