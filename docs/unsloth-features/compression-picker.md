# Feature 2 — Compression / quantization picker (wholesale rip)

Linked: [INDEX](../unsloth-features/INDEX.md)

> "Wholesale rip off that entire feature" — replicate Unsloth's quant picker exactly.

## Unsloth's quant options (exact, from `quant-picker.tsx`)
Order low → high quality. Multiple selectable, ordered by quality.

| Quant | Notes |
|-------|-------|
| IQ2_XXS | requires importance matrix (imatrix) |
| IQ2_M | requires imatrix |
| IQ3_XXS | requires imatrix |
| IQ4_XS | requires imatrix |
| Q2_K_L | |
| Q3_K_M | |
| Q4_0 | |
| Q4_1 | |
| Q4_K_M | **recommended** |
| Q5_K_M | |
| Q6_K | |
| Q8_0 | |
| BF16 | |
| F16 | |

## Size estimation (bits per weight — `GGUF_BPW`)
Model size ≈ `bytes_per_weight × params`.

| bits/weight | Quant options |
|-------------|---------------|
| 1.5 | IQ2_XXS |
| 2 | IQ2_M |
| 2.5 | Q2_K_L |
| 3 | IQ3_XXS |
| 3.5 | Q3_K_M |
| 4 | IQ4_XS, Q4_0, Q4_1, Q4_K_M, Q5_K_M, Q6_K |
| 8 | Q8_0 |
| 16 | F16 |

## Behavior to replicate (from `quant-picker.tsx`)
- **Multi-selectable**, ordered by quality (low → high).
- **"Clear all"** button.
- **"rec" badge** on the recommended option (`Q4_K_M`).
- **Help text**: *"Lower quantization (Q2, Q3) = smaller files but reduced quality.
  Q4–Q5 is a good balance."*
- **Size preview** per option (computed from bits/weight).
- `sizes?: Record<string, string>` maps quant value → "~X GB".

## Balanced profile (owner clarification)
Default the picker toward a **"balanced"** choice: fit as much on the card as
possible while enabling defaults that don't degrade quality or speed too much.
`Q4_K_M` is Unsloth's recommended default — a good starting point.

## Plan (research → build → verify)
1. **Research** — confirm the exact `QUANT_OPTIONS` and `GGUF_BPW` above against the
   live component.
2. **Build picker** — replicate the multi-select, order, clear-all, rec badge, help
   text, and size preview.
3. **Wire to server** — selected quant → server launch argument.
4. **Verify** — picker renders all options, selects/clears, shows sizes, sends the
   right argument.

## Guardrails
- Do **not** launch model inference as a check unless the owner requests it.
- Size estimates are estimates (bits/weight × params), not measured file sizes.
