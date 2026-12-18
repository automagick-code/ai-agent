"""Finding memories by meaning, next to finding them by words.

Works as soon as a small "embedding" model (such as bge-small-en-v1.5, 37 MB) is in the model folder: the app's own
llama-server runs it on the processor, away from the graphics card. Without it, or while it starts, only words count."""
from __future__ import annotations

import array
import hashlib
import json
import math
import re
import threading
import time
import urllib.request
from pathlib import Path

from agent_memory import db

NAME = re.compile(r"(?:^|[-_./\\])(?:bge|gte|e5|minilm|arctic-embed|nomic-embed|embeddinggemma|embedding|embed)(?:$|[-_.\d])", re.I)
MOST = 700 * 2 ** 20                    # bigger ones are not the small kind meant here
NEAR = 0.88                             # two memories this close in meaning: somebody has to look whether they say the same
_lock = threading.Lock()
_state: dict = {"app": None, "server": None, "model": "", "failed": 0.0}


def setup(app) -> None:
    """Which app to take the model folder and llama-server from. Starts nothing yet."""
    if _state["app"] is not app:
        stop()
        _state.update(app=app, server=None, model="", failed=0.0)


def stop() -> None:
    if _state["server"]:
        _state["server"].stop()
    _state.update(server=None, model="")


def find(app) -> str:
    """The smallest embedding model in the model folder, or ""."""
    rows = []
    for model in app.get_scan()["models"]:
        for quant in model["quants"]:
            path = Path(str(quant["path"]))
            if NAME.search(path.name) and path.is_file() and path.stat().st_size < MOST:
                rows.append((path.stat().st_size, str(path)))
    return min(rows)[1] if rows else ""


def _start() -> None:
    """In the background: the first search must not wait for it."""
    from .server import ModelServer
    app = _state["app"]
    try:
        model = find(app)
        if not model:
            _state["failed"] = time.time()
            return
        server = ModelServer(app.server.launcher, app.base / "logs" / "meaning.log", 60)
        _state.update(server=server, model=Path(model).name)
        pooling = "cls" if re.search(r"bge|gte|arctic", model, re.I) else "mean"
        server.start(model, args=["--embedding", "--pooling", pooling, "--gpu-layers", "0", "--ctx-size", "512", "--parallel", "1", "--threads", "4"], key="meaning", label="meaning")
    except Exception:
        _state.update(server=None, failed=time.time())


def ready() -> bool:
    with _lock:
        app, server = _state["app"], _state["server"]
        if app is None:
            return False
        if server:
            state = server.status()["state"]
            if state == "ready":
                return True
            if state == "error":
                _state.update(server=None, failed=time.time())
            return False
        if time.time() - _state["failed"] > 600 and not _state.get("busy"):
            _state["busy"] = True

            def work():
                try:
                    _start()
                finally:
                    _state["busy"] = False
            threading.Thread(target=work, daemon=True).start()
        return False


def embed(texts: list[str]) -> list[list[float]]:
    """One list of numbers per text, each of length 1."""
    body = json.dumps({"input": [t[:1400] for t in texts]}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{_state['server'].status()['port']}/v1/embeddings", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as r:
        rows = sorted(json.load(r)["data"], key=lambda x: x["index"])
    out = []
    for row in rows:
        size = math.sqrt(sum(x * x for x in row["embedding"])) or 1.0
        out.append([x / size for x in row["embedding"]])
    return out


def _vectors(rows: list[dict]) -> dict[int, array.array]:
    """Of every memory, made once and kept until its text changes."""
    model, out, new = _state["model"], {}, []
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS memory_vectors (id INTEGER PRIMARY KEY, mark TEXT, vec BLOB)")
        have = {r["id"]: r for r in c.execute("SELECT * FROM memory_vectors")}
    for r in rows:
        mark = hashlib.sha1(f"{model}\n{r['value']}".encode()).hexdigest()
        if r["id"] in have and have[r["id"]]["mark"] == mark:
            out[r["id"]] = array.array("f", have[r["id"]]["vec"])
        else:
            new.append((r, mark))
    for i in range(0, len(new), 16):
        part = new[i:i + 16]
        vectors = [array.array("f", v) for v in embed([r["value"] for r, _m in part])]
        with db.conn() as c:
            c.executemany("INSERT OR REPLACE INTO memory_vectors (id, mark, vec) VALUES (?,?,?)", [(r["id"], mark, v.tobytes()) for (r, mark), v in zip(part, vectors)])
        out.update({r["id"]: v for (r, _m), v in zip(part, vectors)})
    return out


def closeness(text: str, rows: list[dict], question: bool = True) -> dict[int, float]:
    """Memory number -> how close in meaning (about 0..1). Empty when it cannot be told."""
    try:
        if not rows or not str(text).strip() or not ready():
            return {}
        start = "Represent this sentence for searching relevant passages: " if question and "bge" in _state["model"].lower() else ""
        known, mine = _vectors(rows), embed([start + str(text)])[0]
        return {number: sum(a * b for a, b in zip(v, mine)) for number, v in known.items() if len(v) == len(mine)}
    except Exception:                       # words still work
        return {}


def matches(text: str, rows: list[dict]) -> dict[int, float]:
    """Only those that stand out from the rest, 0..1. What counts as close differs per model, so it is measured against all the others."""
    near = closeness(text, rows)
    if not near:
        return {}
    top, middle = max(near.values()), sum(near.values()) / len(near)
    spread = math.sqrt(sum((x - middle) ** 2 for x in near.values()) / len(near))
    floor = max(middle + 1.5 * spread, 0.45) if len(near) >= 8 else 0.6
    return {n: 0.4 + 0.6 * (x - floor) / ((top - floor) or 1) for n, x in near.items() if x >= floor}
