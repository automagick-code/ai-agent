"""Stand-in for llama-server that behaves like one on a 12 GB card, for the speed test: a made-up MoE or dense model with made-up but
consistent speeds. The texts it logs when the memory is full, and the "timings" fields, are the ones of llama.cpp b12774.

Env: FAKE_CARD = a JSON file {"idle", "total", "used"} that the test's card reader reads; FAKE_KIND = moe | dense | small;
FAKE_HELP = the help text to print; FAKE_BAD = a flag that crashes the server while it answers; FAKE_SLOW = seconds per answer;
FAKE_FOOL = a flag that makes the answers nonsense; FAKE_STARTS = a file that gets one line per start."""
import json
import math
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

args = sys.argv[1:]
if "--help" in args:
    sys.stdout.buffer.write(Path(os.environ["FAKE_HELP"]).read_bytes())
    sys.exit(0)
if "--list-devices" in args:
    print("Available devices:\n  CUDA0: Pretend RTX (12288 MiB, 11000 MiB free)")
    sys.exit(0)
if os.environ.get("FAKE_STARTS"):
    with open(os.environ["FAKE_STARTS"], "a") as f:
        f.write(" ".join(args) + "\n")


def val(flag, default):
    return args[len(args) - 1 - args[::-1].index(flag) + 1] if flag in args else default


card_file = Path(os.environ["FAKE_CARD"])
card = json.loads(card_file.read_text())
card["used"] = card["idle"]
card_file.write_text(json.dumps(card))
kind = os.environ.get("FAKE_KIND", "moe")
LAYERS, PER, FIXED = {"moe": (40, 500, 1500), "dense": (40, 450, 1500), "small": (32, 150, 600)}[kind]
ctx = int(val("--ctx-size", "0")) or 40960
ub = int(val("--ubatch-size", "512"))
kv = ctx * (0.05 if val("--cache-type-k", "f16") == "f16" else 0.027)
auto = "--moe-cache-fit" in args
if auto and os.environ.get("FAKE_NOCACHE"):
    print("GGML_ASSERT(cache) failed", flush=True)
    sys.exit(3)
cache = 4000 if auto else int(val("--moe-cache-mib", "0"))
share = float(val("--moe-cache-cpu-share", "0"))
fixed = card["idle"] + FIXED + kv + ub * 0.6 + (cache + 380 if cache else 0)
flag = "--n-cpu-moe" if kind == "moe" else "--n-cpu-ffn"
if auto:
    out = LAYERS
elif val("--fit", "on") == "on" and flag not in args:
    out = max(0, math.ceil((fixed + LAYERS * PER - (card["total"] - 1024)) / PER))
else:
    out = min(LAYERS, int(val(flag, "0")))
used = int(fixed + (LAYERS - out) * PER)
print("0.00.100.000 I llama_model_loader: loaded meta data", flush=True)
if used > card["total"]:
    print(f"0.01.000.000 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating {PER * 10}.00 MiB on device 0: cudaMalloc failed: out of memory", flush=True)
    print("0.01.000.001 E llama_model_load: error loading model: unable to allocate CUDA0 buffer", flush=True)
    sys.exit(1)
print(f"""0.02.000.000 I load_tensors: offloaded {LAYERS + 1}/{LAYERS + 1} layers to GPU
0.02.000.001 I load_tensors:   CPU_Mapped model buffer size = {out * PER + 200:8.2f} MiB
0.02.000.002 I load_tensors:        CUDA0 model buffer size = {(LAYERS - out) * PER + 900:8.2f} MiB
0.02.000.003 I llama_kv_cache:      CUDA0 KV buffer size = {kv:8.2f} MiB""", flush=True)
card_file.write_text(json.dumps(dict(card, used=used)))
on_card = 1 - out / LAYERS
if cache:                                             # the cache turns misses into hits, a CPU share helps
    on_card += (0.7 if auto else min(0.35, cache / 8000)) * (1 if share else 0.6 if auto else 0.4)
write = 12 + 60 * on_card ** 2 if kind != "small" else 60.0
read = 200 + 500 * on_card + (ub - 512) * 0.12
if val("--load-mode", "auto") == "none":
    read *= 1.02
drafting = "--spec-default" in args or "--spec-type" in args
if drafting:
    write *= 1.3
write, read = write * float(os.environ.get("FAKE_BOOST", "1")), read * float(os.environ.get("FAKE_BOOST", "1"))
FOOL = os.environ.get("FAKE_FOOL", "-") in args


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data):
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.send({"default_generation_settings": {"n_ctx": ctx}} if self.path == "/props" else {"status": "ok"})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/tokenize":
            return self.send({"tokens": list(range(len(req["content"]) // 4))})
        time.sleep(float(os.environ.get("FAKE_SLOW", "0")))
        if os.environ.get("FAKE_BAD", "-") in args:
            print("GGML_ASSERT(n_tokens > 0) failed", flush=True)
            os._exit(3)
        prompt = req.get("prompt") or req["messages"][-1]["content"]
        n_prompt, n = len(prompt) // 4, req.get("n_predict") or min(req["max_tokens"], 200)
        t = {"cache_n": 0, "prompt_n": n_prompt, "prompt_ms": n_prompt / read * 1000, "prompt_per_token_ms": 1000 / read, "prompt_per_second": read,
             "predicted_n": n, "predicted_ms": n / write * 1000, "predicted_per_token_ms": 1000 / write, "predicted_per_second": write}
        if drafting:
            t.update(draft_n=100, draft_n_accepted=60)
        if "prompt" in req:
            return self.send({"content": "x", "timings": t})
        message = {"role": "assistant", "content": ""}
        if FOOL:
            message["content"] = "the the " * 100
        elif req.get("tools"):
            name = prompt.split("notes/")[1].split(".txt")[0]
            message["tool_calls"] = [{"type": "function", "function": {"name": "write_file", "arguments": json.dumps(
                {"path": f"notes/{name}.txt", "content": "Title\n- a"})}}]
        elif "```python" in prompt:
            code = prompt.split("```python\n")[1].split("```")[0]
            message["content"] = f"```python\n{code}\n    def count(self):\n        return 1\n```"
        else:
            message["content"] = "Warm light makes gas bubbles."
        self.send({"choices": [{"index": 0, "finish_reason": "stop", "message": message}], "timings": t})


ThreadingHTTPServer(("127.0.0.1", int(val("--port", "0"))), Handler).serve_forever()
