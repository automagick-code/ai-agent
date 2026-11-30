# Feature 1 — Download from HuggingFace + fix find/load models

Linked: [INDEX](../unsloth-features/INDEX.md)

## Current bug
The find/load models button only detects the **base 2 models** in the folder.
More GGUFs exist in `Models/` but aren't found. This must be fixed first — you can't
download/switch to a model you can't see.

## Unsloth reference
Unsloth's **Library** feature: search HuggingFace, filter by size/type, download, and
load into the server. Components to study:
- `studio/frontend/src/features/library/search.ts` — HF search + filters
- `studio/frontend/src/features/library/library-page.tsx` — the library UI
- `studio/frontend/src/features/library/library-context.ts` — download state/logic

## Desired behavior
1. **Local scan** — enumerate **all** GGUF files in the Models folder (not just the
   base 2). This is the fix for the current bug. Likely the scan is filtering by
   name/pattern too narrowly.
2. **HuggingFace search** — search HF for a model, filter by size/type.
3. **Download** — pull the model into the Models folder (Unsloth uses `download.sh`).
4. **Load** — select a model and pass its path to the server.

## Plan (research → build → verify)
1. **Research** — read Unsloth's library components above; find how it scans local
   models and how it talks to HF.
2. **Fix local scan** — expand the model scan to enumerate all `*.gguf` files in the
   Models folder. Verify it now finds every model that exists.
3. **HF search UI** — build a search box + filters (size, type).
4. **Download** — implement download (decide: pull `download.sh` vs self-host mirror).
5. **Load flow** — wire model selection → server path change.

## Guardrails
- Preserve existing models (don't delete anything).
- Do **not** launch model inference as a check unless the owner requests it.
- Keep download logic testable without hitting the network first.

## Open questions
- Download method: pull `download.sh` scripts vs. self-host a HF mirror?
- Should the local scan also read metadata (params, quant) for display?
