---
base_model:
- deepreinforce-ai/Ornith-1.0-35B
---
#### vLLM
```bash
vllm serve \
    --max-model-len 262144 \
```

#### SGLang
```bash
python -m sglang.launch_server \
    --context-length 262144 \
```

#### Hugging Face Transformers
```python
    temperature=0.6,
    top_p=0.95,
    top_k=20,
```

#### Basic Usage
```python
    temperature=0.6,
    top_p=0.95,
```

#### Atomic.chat/ Ollama / llama.cpp
```bash
# llama.cpp — serve an OpenAI-compatible API on port 8000.
llama-server -hf deepreinforce-ai/Ornith-1.0-35B-GGUF --port 8000 -c 262144

ollama run hf.co/deepreinforce-ai/Ornith-1.0-35B-GGUF
```
