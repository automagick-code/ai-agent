# Unsloth Feature Replication — Planning Index

**Status: Planning only. No code changes.** All Unsloth source below is pulled from
`unslothai/unsloth` (main branch) for reference, not copied into the repo.

## Why this exists
Hermes Agent currently runs on the **Unsloth** backend because its functionality
can't be replicated today. The goal: build our **own server on llama.cpp** (not
Ollama) that replicates Unsloth's key features, so the agent has its own server
with those capabilities.

## Foundation (before these features)
- **Balanced profile** — fit as much on the card as possible; enable defaults that
  don't degrade quality or speed too much. This is the Phase 1 runtime baseline.
  See `docs/ROADMAP.md` Phase 1 for the plan.

## Feature areas to map out tonight

| # | Feature | File | Unsloth source |
|---|---------|------|----------------|
| 1 | Download from HuggingFace + search, fix find/load button | [download-and-load-models.md](download-and-load-models.md) | Library feature |
| 2 | Compression / quantization picker (wholesale rip) | [compression-picker.md](compression-picker.md) | `quant-picker.tsx` |
| 3 | API monitor window (accessible from main screen, copyable) | [api-monitor-window.md](api-monitor-window.md) | `api-monitor-page.tsx` |

## Open decisions (blocked on owner)
1. **Backend**: llama.cpp server (confirmed) — project already uses `llama-server.exe`.
2. **HF download method**: pull `download.sh` scripts vs. self-host a HF mirror.
3. **API window placement**: which panel on the main screen is "default visible".
4. **Compression picker target**: do we expose the full Unsloth list, or a curated
   subset for llama.cpp? (Unsloth's full list is captured in the picker file.)
5. **Prompt preview behavior**: replicate Unsloth's 12k-char head/tail preview with
   full-copy fallback.

## Notes
- The project's own rule: never describe a planned capability as implemented. These
  files are plans, not done work.
- The find/load button currently only detects the base 2 models — more GGUFs exist
  in the folder but aren't found. That's a bug to fix, covered in Feature 1.
