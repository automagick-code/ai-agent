"""Does the model answer in a way that can be read aloud (core/talking.py)? {"do":"compose","set":"lang","part":"spoken"}"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

from core import talking, today

SAYS = ["what is the difference between ram and vram", "give me a list of ten vegetables i can plant in march", "how do i find the largest files in a folder with powershell", "good morning, how are you",
        "explain why my python script says list index out of range", "which one is better for a small web page, flask or django", "make it bigger please", "write me a function that turns celsius into fahrenheit"]


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    port, rows, right, began = app.server.status()["port"], [], 0, time.time()
    for text in SAYS:
        if stop():
            break
        body = {"messages": [{"role": "system", "content": "You are an assistant on this PC."}, {"role": "user", "content": today.under(text) + " " + talking.SPOKEN}], "max_tokens": 6000, "temperature": .7}
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        said = json.loads(urllib.request.urlopen(req, timeout=300).read())["choices"][0]["message"].get("content") or ""
        first = re.split(r"(?m)^\s*-{3,}\s*$", said)[0].strip()
        good = bool(first) and len(first) <= 480 and not re.search(r"```|^\s*[-*|#]|\*\*|`", first, re.M)
        right += good
        rows.append(f"{'good  ' if good else 'NOT   '} {text}\n    ALOUD: {first[:600]!r}\n    BELOW: {len(said) - len(first)} characters")
    (out / "summary.md").write_text(f"# Read aloud\n\n## all: {right} of {len(rows)} right; finished, {time.time() - began:.0f} s\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
