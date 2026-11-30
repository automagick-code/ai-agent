# Project brief and north star

Updated 2026-11-26. This document records the owner's confirmed direction. Unresolved implementation choices are marked as proposals or open questions.

## North star

Build a dependable long-horizon agent that can take a user task, plan it, execute the steps, request feedback when it needs a decision, use other agents for bounded sub-tasks, and verify the result. It must preserve enough task and memory state to keep working through long contexts and across application restarts.

The local model is the preferred orchestrator because the owner wants local-first operation and wants to improve local-model performance. The model provider must remain replaceable. A local model may plan itself, ask an online model to formulate or review a plan, or carry out a plan supplied by an online model. Local and remote worker agents are both in scope. A browser-based copy/paste relay is an idea to evaluate for online models that lack a suitable API.

The central product problem is long-horizon reliability. Before implementing that agent loop, the owner has clarified that the local model/runtime must first be profiled and tuned so planning experiments are not confounded by an unknown or poorly configured inference setup. See [`MODEL_RUNTIME_AND_RESOURCES.md`](MODEL_RUNTIME_AND_RESOURCES.md) and [`ROADMAP.md`](ROADMAP.md) for the prerequisite phases.

## Owner-confirmed requirements

- Windows-first standalone application, separate from Hermes at runtime.
- The app owns its model-server processes and should be able to start additional servers for worker agents.
- Local orchestration is preferred; online models are permitted as planners, reviewers, or workers when needed.
- The owner wants broad computer control: files, commands, applications, and eventually WSL. The desired initial operating mode has no per-action confirmation dialogs and no app-imposed sandbox traps. A configurable permission structure may be added much later.
- Long tasks must have a visible progression: plans or summaries, actions, results, and verification. A useful running summary is acceptable when a model does not expose meaningful reasoning text. Raw model-emitted reasoning can be shown when available, but the app should not depend on hidden reasoning tokens as its record of work.
- The app will need structured memory that is easy to retrieve, inspect, and update, including global guidance and more detailed project/tool areas.
- Server configuration should expose options supported by the installed runtime with explanatory help, valid ranges, and logic to suggest values appropriate to the model and machine. The model/runtime profile is a prerequisite to the agent loop.
- The app should monitor resource use and manage server lifecycle when adding workers or changing model allocations.
- Tools and skills should be searchable, extensible, and validated. Repeated documentation or invocation mistakes should produce durable, reusable correction notes.
- Every meaningful capability should be available to agents through a documented CLI and to the owner through GUI controls backed by the same operation and saved state. Help should be searchable and linked across both surfaces.
- Hermes is a source of inspiration for selected behaviors. Its pieces should be inspected and understood before adopting or integrating them.
- Documentation must let another model quickly understand current behavior, intended behavior, partial work, decisions, and open questions.

## Design direction (proposed, not yet locked)

- Keep a provider-neutral orchestrator interface, with llama.cpp as the first local provider and online provider adapters added behind the same task/response contract.
- Keep durable task state separate from the chat transcript. Store steps, dependencies, status, outputs, feedback, and verification evidence so the agent can resume.
- Consider human-readable Markdown as the canonical memory content and SQLite as an index/search layer. Preserve source notes and provenance so summaries can be checked and rebuilt. The owner has not selected a storage design yet.
- Build tools around explicit schemas and manifests. Validate names, descriptions, argument shapes, and any length limits before a tool or skill becomes available to the agent.
- Record an append-only activity history for debugging and recovery, even when normal execution does not stop for per-action approval.
- Make resource decisions from measured capabilities and live availability. A configuration suggestion should be explainable and adjustable; SSD storage can extend persistence/cache capacity but should be treated as slower than RAM/VRAM.

## Current baseline

The app currently launches a local llama.cpp server and provides a browser-backed desktop shell with integrated chat, first-run setup, settings, and chat history in the browser profile. The app-shell rewrite is awaiting an owner-driven visual and interaction check. The orchestration, durable task state, memory system, worker agents, full-system tools, and resource scheduler are not implemented.

## Success criterion for the first agent milestone

The owner and agent will choose representative long tasks before implementation. The agent milestone is ready to expand only after it can carry a task across multiple dependent steps, retain and retrieve relevant state, recover after interruption, incorporate user feedback, delegate a subtask through a defined interface, and verify completion with evidence. The exact task set and pass criteria remain open until the owner provides examples.

## Product principles

1. Local-first behavior with replaceable model providers.
2. Durable task state and traceable evidence matter more than a long transcript.
3. A compact, verified end-to-end agent comes before a large toolbox.
4. Keep decisions, actions, and outcomes inspectable and recoverable.
5. Prefer integrated contracts and coherent components over stitching together unrelated code.
6. Treat Hermes as a reference to learn from, not as an automatic code source.
