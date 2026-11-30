# Settings UI: Plan

**Status:** DRAFT for approval — do not start the 232 descriptions until the taxonomy + workflow below are approved.
**Goal:** Replace the raw-help-text hover tooltip with real, non-technical descriptions, and reorganize 232 settings into useful flat categories.
**Ground truth (measured, not guessed):**
- **268** raw llama-server flags parse
- **232** are visible in the GUI
- Current groups: a handful of "common" groups + a big pile of auto-categorized `Advanced · <sub>` groups (e.g. `Advanced · Speculative decoding` = 43 flags).
- Value kinds: numbers (84), text (82), booleans (48), enums (16), number-or-enum (2).

---

## 1. What's changing

| | Now | After |
|---|---|---|
| Tooltip | Replicates the raw `--flag` help text (e.g. "Number of layers to store in VRAM") | A plain-English "what this does and why it matters" description written for a non-technical user |
| "Available in model" | Shown as text | Removed — unavailability is shown by **graying out** the control |
| Layout | Huge list that collapses into nested `Advanced ·` groups | **Flat sections**, one per useful category, each with its flags |
| Descriptions | None (raw help) | Every setting gets a description, expandable with a chevron |
| Compile-time notes | None | Flags that need a build flag (e.g. `-fa` needs `--flash-attn` at compile time) get a small note |

---

## 2. Proposed flat taxonomy

Flat = each flag belongs to **exactly one** category. No nested `Advanced ·` groups. Proposed groups (all 232 flags map to one):

| Category | What it's for | Approx. flags |
|---|---|---|
| **Model files** | Where models come from, adapters, presets | ~10 |
| **GPU & memory placement** | Which layers live on GPU vs CPU (the `-ngl` family) | ~14 |
| **Model loading & cache** | How weights are read + the context cache type | ~9 |
| **Memory management** | Keeping the KV cache / big ops off the GPU to save RAM | ~8 |
| **Context & throughput** | How long the memory is + how many requests run at once | ~18 |
| **Reasoning** | How long/how hard the model thinks before answering | ~8 |
| **Sampling** | How likely each next word is (temperature, top-p, seed…) | ~15 |
| **Speculative decoding** | Guess-and-check to speed up generation | ~43 |
| **Chat & formatting** | How the model's raw output becomes chat messages | ~7 |
| **Multimodal** | Images / audio / vision | ~15 |
| **Tools & agents** | Letting the model call tools / MCP | ~19 |
| **Embeddings & ranking** | Search vectors + re-ranking | ~5 |
| **CPU scheduling** | Threads, NUMA, process priority | ~12 |
| **Network & server** | Host/port/SSL/CORS, metrics, API | ~13 |
| **Logging & diagnostics** | Verbose logging, tensor checks | ~12 |

The exact counts and group names are **provisional** — I'll refine as I assign flags. The point is: each flag has one clear home, and no group is a grab-bag.

---

## 3. Proposed layout

- **Left:** flat category list (the ~15 above). Click to jump.
- **Right, under each category:** each setting is a row — a control (toggle/slider/dropdown) with its name and default value.
- **Below each row:** a one-line purpose, and an expandable full description (chevron). No giant page that has to be collapsed.
- **Availability:** control greys out if the model can't use it; the reason can be shown on hover.
- **Compile-time:** a small "⚙ needs a build change" tag on flags that require recompiling the server (e.g. flash attention, jinja, speculative decoding).

---

## 4. Data structure

Descriptions live in one structured source (not scattered in the app code), so they're editable without touching the app:

```json
{
  "flag": "--gpu-layers",
  "name": "Layers on the GPU",
  "default": "auto",
  "type": "number",
  "category": "GPU & memory placement",
  "description": "How many layers of the model to keep on the graphics card. Put more on the GPU and generation is faster, but it also uses more graphics memory. If your card runs out of memory it will just put whatever's left on the normal computer memory instead.",
  "grays_out_if_unavailable": true,
  "needs_build": false
}
```

---

## 5. Workflow (so you can approve before I start the bulk)

1. I assign every flag to a category above (mostly automatic from the flag name; a few need judgment).
2. For each flag I look it up (llama.cpp docs / GitHub) and write a one-sentence, non-technical description.
3. I deliver in **batches of ~20** grouped by category, so you can approve/reject descriptions as I go. I never write 232 at once.
4. Availability + compile-time notes come from the server itself (the `--help` output already tells us the default and whether a flag is available; the build flags are known from llama.cpp's CMake options).
5. Once descriptions are approved, I wire them into the UI and build the flat layout.

---

## 6. Sample descriptions (quality check)

- **`--gpu-layers`** (GPU & memory placement): "How many layers of the model to keep on the graphics card. Put more on the GPU and generation is faster, but it also uses more graphics memory. If your card runs out of memory it will just put whatever's left on the normal computer memory instead."
- **`--flash-attn`** (Context & throughput): "Flash Attention. A faster way of doing the math the model does on long messages. On most modern cards it's already on automatically, so you usually don't need to touch it. Turn it off only if you're experimenting and something's acting up." — ⚙ needs a build change
- **`--kv-offload`** (Memory management): "Move the memory cache that stores your message history off the graphics card and onto normal memory. Saves graphics memory but is slower. On. Only turn off if your card is running out of memory."
- **`--speculative-decoder`** (Speculative decoding): "Let a smaller model guess the next words so the big model can check them all at once instead of one at a time. Can make long answers come out faster. Needs the server to be rebuilt to use it." — ⚙ needs a build change
- **`--jinja`** (Chat & formatting): "Use the fancy chat-template engine (Jinja) to build the prompt. Almost all modern models expect this, so keep it on unless a model isn't formatting correctly." — ⚙ needs a build change

---

## 7. Open questions (your call)

1. **Flat ~15 categories, or fewer bigger ones?** I can merge small ones (e.g. Embeddings & Ranking into Tools & Agents).
2. **Expandable descriptions (chevron)** — fine, or do you prefer everything always visible?
3. **Compile-time tag** — keep the ⚙ marker, or call it something else?
4. **Batch size for approval** — 20 is my default; say the number.
