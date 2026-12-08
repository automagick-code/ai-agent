# Command-line and GUI feature parity

Status: product requirement. The project has a GUI launcher and a narrow model/resource-report CLI; it does not yet have a general-purpose agent/project CLI.

## Goal

Agents should be able to use a documented command-line surface, while the owner can find and control the same capabilities directly in the GUI. Tools, settings, saved tasks, memory, agent runs, and server configuration should have a clear mapping between both surfaces and linked help.

## Shared behavior rule

The CLI and GUI should call the same application services and use the same schemas, validation, state store, and permission/resource policy. Avoid implementing one behavior twice. A GUI action should correspond to a documented operation; a CLI command should be discoverable in the GUI where direct control is meaningful.

## Implemented vertical slice: model/resource report

| Item | Mapping |
|---|---|
| Stable identifier | `resources.report` (`resource_report.build_report`) |
| CLI | `python3152/python.exe main.py --report-resources [--goal <goal-id>] [--reserve-percent 0..50] [--format json-or-text]`; goal IDs are `fit_headroom`, `speed_memory`, and `maximum_safe_context`; JSON is the default. |
| GUI | Settings → **Model & server** → **Recalculate capacity**; goal and VRAM reserve are selectable. |
| Saved state | No report or recommendation is persisted. Current model/server settings are read from `config/ui_settings.json`, with `config/config.json` defaults. |
| Help | CLI `--help`; [model/runtime design](MODEL_RUNTIME_AND_RESOURCES.md); report confidence and warnings are part of the response. |
| Validation | Shared service validates goal ID and whole-number VRAM reserve in the 0–50 range. Does not write settings, start/stop a server, or run inference. |

The report uses the same service from CLI and GUI. The CLI is intentionally narrow and does not yet expose general agent or project operations.

The curated settings list is visible/searchable under **Model & server** and comes from the configured executable's `--help`, filtered for configuration-relevant options. Typed overrides are editable and validated in the GUI, persisted in per-machine settings, and shown in a side-effect-free command preview. CLI parity for option editing and goal-based auto-adjustment are not implemented yet.

Planned layers:

1. **Core services:** typed operations for settings, models, tasks, memory, tools, agents, resources, and logs.
2. **CLI adapter:** stable command names, `--help`, machine-readable output for agents, clear errors/exit codes, and examples.
3. **GUI adapter:** visible controls for the same operations, with status and saved state connected to those services.
4. **Help registry:** one source for command/feature names, descriptions, arguments, valid ranges, examples, troubleshooting, and links to full documentation.

## Mapping requirement

For each implemented capability, maintain a table in the relevant feature documentation with:

| Item | Required mapping |
|---|---|
| Stable identifier | Service operation/tool ID used by CLI, GUI, logs, and docs |
| CLI | Command/subcommand, arguments, output format, and exit behavior |
| GUI | Page/category/control and where its state is shown |
| Saved state | Schema, storage location, ownership, and edit/export behavior |
| Help | Short description, detailed docs link, valid values/ranges, examples, and recovery guidance |
| Validation | Shared rules and the error a user/agent sees |

No feature is considered fully mapped if an agent can invoke it only through an undocumented implementation detail or the owner can only change it by editing a file by hand.

## Settings and help design

- Define settings in a typed catalog/schema rather than scattering independent labels and defaults across the UI and CLI.
- Each setting should provide a stable key, category, type, default, valid range or choices, units, restart impact, short description, detailed explanation, and applicable model/server versions.
- Show concise hover/focus tooltips in the GUI. Provide a built-in searchable help surface that searches settings, commands, tools, saved concepts, and linked docs.
- Make the same help available to agents through CLI help and machine-readable schema output (for example, a JSON schema/catalog command).
- For numeric controls, show minimum/maximum and explain what the bounds mean. Validate on both surfaces through shared code.
- Keep advanced/raw text configuration inspectable, but parse/validate it through the same catalog when possible. Explain unknown options instead of silently dropping them.
- Link GUI controls to full docs and link docs back to the precise GUI category and CLI command.

## Saved state

Tasks, memories, tool/skill definitions, settings, provider profiles, and agent-run records need explicit read/list/create/update/export behavior. The GUI should allow direct inspection and supported editing. The CLI should allow agent-friendly search and structured manipulation. Every store must document its canonical source, schema version, backup/export path, and how to recover invalid data.

Secrets require special handling: never print them into logs/help output, and document their storage and redaction rules before adding remote provider credentials.

## Compatibility and rollout

1. Define IDs and shared schemas before adding many commands or controls.
2. Implement one complete vertical slice across service, CLI, GUI, help, persistence, validation, and verification.
3. Test agent invocation and direct owner control against the same saved state.
4. Add compatibility/version guidance before changing command names or saved schemas.

This is a future architecture requirement. Do not claim parity or expose placeholder commands as implemented behavior until each surface reaches the shared operation.
