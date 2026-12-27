---
base_model:
- mistralai/Mistral-Small-3.1-24B-Base-2503
---
## Key Features
- **Context Window**: A 256k context window.

#### vLLM (recommended)
1. Spin up a server:
```
vllm serve mistralai/Devstral-Small-2-24B-Instruct-2512 \
    --max-model-len 262144 --tensor-parallel-size 2 \
    --tool-call-parser mistral --enable-auto-tool-choice
```

#### Transformers
```python
    temperature=0.15,
```
