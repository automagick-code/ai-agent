---
base_model: deepreinforce-ai/Ornith-1.0-35B
---
## Recommended 256K launch commands

### Q4: CPU experts in layers 24–39

```bash
llama-server --jinja --host 0.0.0.0 --port 8080 \
  -m Ornith-1.0-35B_Q4_K_M_imatrix.gguf \
  --n-gpu-layers 99 --n-cpu-moe 0 \
  -ot "blk\\.(2[4-9]|3[0-9])\\.ffn_.*_exps\\.weight=CPU" \
  --ctx-size 262144 --parallel 1 \
  --flash-attn on --cache-type-k turbo3 --cache-type-v turbo3 \
  --batch-size 2048 --ubatch-size 256 --cache-reuse 256
```

### Benchmarks

* SWE-Bench Verified, Pro and Multilingual: using OpenHands harness with temp=1.0, top_p=0.95, 256k context window.
