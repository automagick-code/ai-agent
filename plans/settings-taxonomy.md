# Settings Taxonomy

Flat, one category per flag. Provisional — counts refined as flags are assigned.
Source of truth for the plan: `plans/settings-ui-plan.md`.

## Categories

- **Model files** — model path, model URL, adapters (LoRA/control vectors), presets, model metadata overrides
- **GPU & memory placement** — `--gpu-layers`, `--n-gpu-layers`, `--n-cpu-layers`, `--split-mode`, `--tensor-split`, `--moegpu`, `--cpu-moe`, `--override-tensor`, `--ngl`
- **Model loading & cache** — `--cache-type-k/v`, `--kv-unified`, `--load-mode`, `--lazy-mode`, `--repack`, `--no-host`, `--mmap`, `--check-tensors`
- **Memory management** — `--kv-offload`, `--op-offload`, `--cpu-offload`, `--mlock`, KV cache quantization, `--graph-cap`, `--graph-ctx`
- **Context & throughput** — `--ctx-size`, `--n-parallel`, `--batch-size`, `--threads`, `--flash-attn`, `--num-batch`, `--graph-type`, `--rope-scaling`, `--yarn-*`
- **Reasoning** — `--reasoning`, `--reasoning-format`, `--reasoning-effort`, `--predict`, `--warmup-think`, `--think-threshold`
- **Sampling** — `--temp`, `--top-k`, `--top-p`, `--min-p`, `--seed`, `--samplers`, `--n-probs`, `--penalties`, `--mirostat`
- **Speculative decoding** — `--speculative-decoder`, `--speculative-decoder-model`, `--speculative-decoder-headroom`, `--spec-default`, `--ngram`, `--draft-*`
- **Chat & formatting** — `--chat-template`, `--jinja`, `--chat-template-file`, `--keep`, `--skip-chat-parsing`, `--prefill`
- **Multimodal** — `--vision`, `--image`, `--audio`, `--tts`, `--image-size`, image/audio decode
- **Tools & agents** — `--tools`, `--mcp`, `--agent`, `--tool-call`, function-calling, `--allowed-tools`
- **Embeddings & ranking** — `--embedding`, `--rerank`, `--embedding-dim`
- **CPU scheduling** — `--numa`, `--prio`, `--thread-affinity`, `--affinity`, `--numa-stride`
- **Network & server** — `--host`, `--port`, `--cors`, `--ssl`, `--endpoint-metrics`, `--api`, `--origin-check`
- **Logging & diagnostics** — `--verbose`, `--log-file`, `--check-tensors`, `--perf-log`, `--dump-histogram`

## Known compile-time (needs build) flags

These require the server to be **recompiled** (llama.cpp CMake `-D` option). Marked in the UI.

| Runtime flag | Build option | What it enables |
|---|---|---|
| `--flash-attn` | `-DGGML_FLASH_ATTENTION=ON` | Flash Attention (`-fa`) |
| `--jinja` | `-DGGML_JINJA=ON` | Jinja chat templates |
| `--speculative-decoder` | `-DSPEC_DECODER=ON` | Speculative decoding |
| `--rag` | `-DRAG=ON` | Retrieval-Augmented Generation |
| `--offload-kv` | `-DOFFLOAD_KV=ON` | KV cache offload |
| `--offload-op` | `-DOFFLOAD_OP=ON` | Offload host tensor ops |
| `--cpu-offload` | `-DCPU_OFFLOAD=ON` | Move MoE experts to CPU |
| `--mmap` | `-DMAP=ON` | Memory-map the model file |
| `--mlock` | `-DMLOCK=ON` | Lock model in RAM |
| `--rope` (rare types) | `-DROPE_FFN` / `-DROPE_NORM` | Special rope + FFN fast paths |

## Workflow

1. Assign every flag to a category above (automatic from name; judgment cases resolved in `plans/settings-ui-plan.md` batch approvals).
2. Write descriptions in batches of ~20, per `plans/settings-ui-plan.md` §5.
3. Compile-time flags cross-checked against the table above.
