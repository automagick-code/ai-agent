# Development and operating guide

Updated 2026-11-26.

## Continue development or hand off to another agent

Read [`CONTRIBUTING.md`](../CONTRIBUTING.md), [`AGENTS.md`](../AGENTS.md), and [`WORKFLOW.md`](WORKFLOW.md). Before edits, inspect Git status and the active [`task record`](tasks/README.md). The workflow requires a small scoped task, an incrementally updated record, appropriate checks, synchronized docs, a reviewed diff, and a focused Git commit. Keep incomplete owner checks explicit so another agent doesn't mistake source edits for verified behavior.

Every future capability should follow the shared CLI/GUI/help contract in [`CLI_GUI_PARITY.md`](CLI_GUI_PARITY.md). The project currently has a narrow model/resource-report CLI, not a general command-line agent interface.

## Normal use

1. Keep the model `.gguf` file in `Models` (or select its existing folder in the setup wizard).
2. Double-click `run.bat`.
3. On first run, follow the three setup steps: model folder/file, llama-server executable, and context/GPU-layer/token/thinking limits.
4. The configured model starts automatically. First load may take time.
5. Use the model picker and effort selector at the bottom of the chat composer. The effort options apply separate reasoning-token budgets; the configured response-token limit still caps all generated tokens.
6. Use **Details** at the bottom of the chat to check server health and see its port, process ID, executable, and recent log output.
7. Close the app window to stop the owned model server. Model changes and saved server-setting changes restart it automatically.
8. Open **Settings** to edit server configuration or **Run setup wizard** from the menu to repeat setup. The wizard's **Close setup** button exits without saving.

## Development versus test/run

For now, source and runtime live in the same working folder. `run.bat` always uses the bundled `python3152/pythonw.exe`; a system Python install is not needed to launch. Edit source, review the diff, and commit a Git checkpoint before larger changes. A separate test installation would need copies or links for several gigabytes of model data and over a gigabyte of runtime binaries, so it is not currently worthwhile. When a distributable build is needed, create a separate release assembly then.

## Runtime assets and settings

- `python3152/`: portable Python runtime; ignored by Git.
- `Models/*.gguf`: local model files; ignored by Git. The model must be supplied locally.
- `runtime/llama.cpp/`: official llama.cpp CUDA release binaries and DLLs; ignored by Git. Notices and source/version record remain tracked.
- `config/config.json`: small source-controlled defaults used by the launcher.
- `config/ui_settings.json`: machine-specific wizard choices; ignored by Git.
- `logs/llama-server.log`: llama-server output; ignored by Git and useful for diagnosis.
- `USER`: local owner workflow notes; deliberately kept local and ignored.

## Restore llama.cpp runtime

If `runtime/llama.cpp/llama-server.exe` is absent, run `install_llama_runtime.ps1` from PowerShell. It downloads the pinned official b12774 CUDA 12.4 archives, checks their SHA-256 hashes, checks archive paths, expands them into the runtime directory, and prints the server version. It needs internet access. The main Python runtime and model are not downloaded by this script.

## Safe source checks

Use bundled Python where possible:

```powershell
Set-Location C:\Users\Ghost\ai-agent
.\python3152\python.exe -m py_compile .\gui.py .\main.py
.\python3152\python.exe -m unittest discover -s .\tests -v
```

The compile command checks syntax. The standard-library suite exercises request effort budgets, SSE parsing, GGUF headers, report composition, CLI JSON, and the GUI report endpoint without model inference. Do not start model inference as a routine check; it consumes VRAM and can conflict with Hermes or other model processes. Ask the owner to run the documented live chat check when hardware behavior needs verification.

## Read-only model/resource report

Run the same report service available from Settings → **Hardware & model**:

```powershell
.\python3152\python.exe .\main.py --report-resources --goal fit_headroom --reserve-percent 20 --format json
```

Available goals are `fit_headroom`, `speed_memory`, and `maximum_safe_context`; output can be `json` or `text`. The report invokes the bundled `llama-fit-params.exe` for each GGUF found in the configured model folder, so it may take several seconds and briefly initialize the CUDA backend. It does not start `llama-server`, perform token generation, alter saved settings, or apply a recommendation. If llama.cpp and `nvidia-smi` disagree on free VRAM, candidate fit margins add the positive discrepancy to the selected reserve and disclose that adjustment. Speed ranking is reported as unavailable until comparable performance data exists. Treat all fit estimates as estimates until actual server loads calibrate them.

## Common issues

- **A command window appears:** launch via `run.bat`; it invokes `pythonw.exe`. The batch file itself exits quickly.
- **No standalone app window:** confirm Edge or Chrome is installed. The app falls back to the default browser if it cannot find either executable.
- **No models in wizard:** verify the folder contains `.gguf` files and that the path is correct.
- **Server executable not found:** restore the runtime with `install_llama_runtime.ps1`, then verify the configured executable path in Settings.
- **CUDA initialization failure:** inspect `logs/llama-server.log`; verify NVIDIA driver/runtime compatibility and that the installed runtime is the CUDA build.
- **Not enough VRAM:** stop another local model, lower CUDA GPU layers, or reduce context size. `gpu_layers=0` requests CPU-only inference.
- **Server exits after start:** inspect the last lines of `logs/llama-server.log`; likely causes include missing CUDA DLLs, unavailable model, VRAM exhaustion, or unsupported model/runtime combination.
- **No visible reply after a long wait:** check **Details** and `logs/llama-server.log`. A prior failure used all 4096 generated tokens in hidden reasoning and was marked truncated. Use Off/Low effort first; the UI streams reasoning and final text separately.
- **A reasoning-only response:** lower the effort or increase the maximum generated tokens in Settings. The token cap includes reasoning and final text; the effort budget reserves a smaller amount for thinking.

## Git workflow

Run `git status --short` before staging. Review that model weights, Python, runtime DLLs/executables, settings, logs, and owner notes are ignored. Commit source/doc changes as checkpoints. Never use a broad cleanup command against the project folder.
