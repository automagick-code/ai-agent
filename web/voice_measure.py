"""How long does listening take on THIS PC, also while a test keeps the processor busy? {"do": "voice", "files": ["logs/_send/a.wav"]} in the bench inbox; the result goes to logs/voice_speed.json. Runs on the side, whatever else runs."""
from __future__ import annotations

import json
import os
import threading
import time
import wave
from pathlib import Path

from core import voice, voice_server


def _one(base, sound: bytes) -> dict:
    began = time.monotonic()
    try:
        text = voice.hear(base, sound)
    except ValueError as exc:
        text = f"ERROR {exc}"
    return {"seconds": round(time.monotonic() - began, 2), "way": voice.last["way"] or "kept loaded", "text": text[:120]}


def run(app, req: dict) -> None:
    def work() -> None:
        base, out = Path(app.base), {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "cores": os.cpu_count(), "threads": voice_server.threads(), "models": voice.models(app.base), "rows": []}
        try:
            for name in req.get("files") or []:
                file = (base / str(name)).resolve()
                if base.resolve() not in file.parents:
                    continue
                with wave.open(str(file)) as w:
                    long = round(w.getnframes() / w.getframerate(), 1)
                sound, usual = file.read_bytes(), voice_server.FIRST
                for first in (0, usual):
                    voice_server.stop()
                    voice_server.FIRST = first
                    from web import api_bench
                    for n in range(3):
                        out["rows"].append({"sound": long, "first": bool(first), "start": n == 0, "test runs": bool(api_bench._state.get("running")), **_one(app.base, sound)})
                voice_server.FIRST = usual
                exe = voice_server.exe
                try:                                  # the old way, to compare
                    voice_server.exe = lambda base: None
                    voice_server.stop()
                    out["rows"].append({"sound": long, "old": True, **_one(app.base, sound)})
                finally:
                    voice_server.exe = exe
        except Exception as exc:
            out["error"] = f"{type(exc).__name__}: {exc}"
        voice_server.stop()
        (base / "logs" / "voice_speed.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    threading.Thread(target=work, daemon=True).start()
