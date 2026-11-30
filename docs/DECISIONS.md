# Decisions and rationale

Updated 2026-11-26. Revisit a decision when the owner changes direction or implementation evidence contradicts it.

## Standalone from Hermes

**Decision:** this app starts its own local llama.cpp server child process.

**Reason:** Hermes is the coding/development agent, not a runtime component of the app being built. Depending on Hermes would make the app unavailable when Hermes is closed and couple two independent projects.

## Native CUDA llama.cpp

**Decision:** use the project-local Windows x64 CUDA llama.cpp release build.

**Reason:** the owner asked for native CUDA rather than Vulkan and has an NVIDIA RTX 3060. llama.cpp provides the server and built-in browser chat without requiring a separate Python binding.

## Integrated chat and replaceable model providers

**Current direction:** chat belongs in the app's main window. The local llama.cpp server is the first model provider, and the orchestration layer must remain provider-neutral so an online planner or worker can be added.

**History:** the first working version opened llama.cpp's bundled chat in another window. The owner later clarified that the app should feel like a normal chat application, so this was replaced in source with integrated chat.

**Open implementation details:** the current integrated chat calls the local OpenAI-compatible endpoint and returns a complete response after generation. Streaming, online providers, and a browser-mediated copy/paste relay are future work.

## Browser app-mode window

**Decision:** show the Python-served local UI in Edge/Chrome `--app` mode.

**Reason:** this creates a standalone-looking window without bringing in a GUI framework or pip dependency. It remains a browser-backed UI, not a native compiled desktop window.

## Project-local runtime assets

**Decision:** keep portable Python, GGUFs, CUDA runtime binaries, settings, and logs next to the project, while excluding them from Git.

**Reason:** the user can launch from one folder and doesn't need to install/manage system Python. Git history remains small and reviewable. The installer script can restore the llama.cpp binaries; Python and model acquisition remain local setup tasks.

## One working folder for development and use (for now)

**Decision:** do not maintain a second clone/test install during this early stage.

**Reason:** Python, model weights, and runtime consume substantial space; duplicating them is wasteful and creates configuration drift. Git commits provide recovery checkpoints. A release folder should be assembled later when packaging is a real milestone.

## Preserve old code as archive

**Decision:** move disconnected/uncertain modules and aspirational plans to clearly labeled archives rather than deleting them.

**Reason:** the user asked for an audit and cleanup but wants future ambitions retained. Preserving the material avoids losing ideas while keeping the active project map clear. The old tool modules can perform local file or command actions and need review before reuse.

## Long-horizon orchestration is the primary success criterion

**Owner-confirmed direction:** build the ability to plan and execute dependent steps over long tasks, maintain durable state, incorporate feedback, delegate work, and verify outcomes before expanding secondary features.

**Implementation is still open:** evaluation tasks, storage format, online provider method, and initial worker concurrency must be agreed with the owner. See `docs/PROJECT_BRIEF.md` and `docs/ROADMAP.md`.

## Profile and tune the local model before building agent logic

**Owner-confirmed priority:** first inspect the actual GGUF metadata, machine resources, and exact llama.cpp build; establish a measured, understandable server profile before implementing the task planner/orchestrator.

**Reason:** model quality, context capacity, latency, and memory pressure affect every later agent experiment. Without a stable baseline, failures in task execution would be hard to distinguish from a weak or poorly loaded model.

**Implementation direction:** start read-only (inventory, metadata, supported flags, and repeatable measurements), then add validated settings and safe server restart/rollback, then resource monitoring and bounded recovery. Evaluate specialized MoE/SSD runtimes only when the current profile and target model demonstrate a need. See `docs/MODEL_RUNTIME_AND_RESOURCES.md`.

## Broad computer access is a future requirement

**Owner-confirmed direction:** the eventual agent should be able to operate the local computer and WSL without per-action prompts or an app-imposed sandbox. A configurable restriction system may be added much later.

**Boundary:** the application can run with the Windows account's authority. Administrator-only actions still depend on Windows elevation and UAC. The app must describe that accurately and must not claim to bypass the operating system.

## Local Git identity

**Decision:** use a repository-only placeholder identity if Git needs one; do not change global Git settings.

**Reason:** Git can create the requested local checkpoint without guessing a personal name/email or changing other repositories.
