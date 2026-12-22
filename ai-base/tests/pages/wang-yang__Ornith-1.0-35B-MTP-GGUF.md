---
base_model:
  - deepreinforce-ai/Ornith-1.0-35B
base_model_relation: quantized
---
## Performance (M3 Max, measured, real-prompt benchmark)

| Mode | tok/s | Speedup | MTP acceptance | mean accepted len |
|---|---|---|---|---|
| AR (no MTP) | 66.6 | 1.00× | — | — |
| **draft-mtp n_max=1** | **83.8** | **1.26×** | 92.2% | 1.92 |
| draft-mtp n_max=2 | 82.8 | 1.24× | 82.5% | 2.65 |

## Usage (llama.cpp)

```bash
llama-server -m Ornith-1.0-35B-Q6_K-MTP.gguf -ngl 99 -c 32768 \
  --spec-type draft-mtp --spec-draft-n-max 1 --port 8080
```
