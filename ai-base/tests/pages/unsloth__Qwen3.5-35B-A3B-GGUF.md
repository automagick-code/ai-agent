---
base_model:
- Qwen/Qwen3.5-35B-A3B
---
- Context Length: 262,144 natively and extensible up to 1,010,000 tokens.

### Best Practices

- Thinking, general: `temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0`
- Thinking, precise coding: `temperature=0.6, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0`
- Instruct, general: `temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0`
- Instruct, reasoning: `temperature=1.0, top_p=1.0, top_k=40, min_p=0.0, presence_penalty=2.0, repetition_penalty=1.0`

Disable thinking via `--chat-template-kwargs '{"enable_thinking":false}'`.
