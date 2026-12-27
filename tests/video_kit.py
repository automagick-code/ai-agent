"""For the tests of core/video: small videos made on the spot, a listening program that only pretends, a model that answers from a list."""
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from core import permissions
from core.video import jobs

HERE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
WHISPER = '''#!{python}
import json, sys, wave
a = sys.argv
if "--help" in a: sys.exit(0)
with wave.open(a[a.index("-f") + 1]) as w: long = w.getnframes() / w.getframerate()
rows = [dict(offsets=dict([("from", n * 2000), ("to", min(int(long * 1000), n * 2000 + 1900))]), text=f" Sentence {{n}}. [MUSIC]") for n in range(max(1, int(long // 2)))]
json.dump(dict(result=dict(language="en"), transcription=rows), open(a[a.index("-of") + 1] + ".json", "w"))
'''


def make(path: Path, seconds: float = 6, picture: str = "testsrc", size: str = "320x180", sound: str = "sine=440", more=()) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"{picture}=s={size}:r=30:d={seconds}", *(["-f", "lavfi", "-i", f"{sound}:d={seconds}"] if sound else []), "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", *more, str(path)], check=True)
    return path


def app(top: Path, **agent):
    base = top / "app"
    (base / "config").mkdir(parents=True, exist_ok=True)
    (top / "work").mkdir(exist_ok=True)
    now = {"folders": [str(top / "work"), str(top / "v")], "agent": {"video.on": True, **agent}}
    return SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: now, change=lambda f: now.update(f(now))), server=SimpleNamespace(status=lambda: {"state": "ready", "port": 1}))


def access(a, chat: str = "c1"):
    return permissions.Access(a, chat)


def voice(base: Path) -> None:
    top = base / "runtime" / "voice"
    (top / "program").mkdir(parents=True)
    exe = top / "program" / "whisper-cli"
    exe.write_text(WHISPER.format(python=sys.executable))
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    (top / "ggml-small.en.bin").write_bytes(b"x")


def model(asked: list):
    """In place of ask_model.asker: fills in every form."""
    def asker(_port):
        def ask(question, shape, system=""):
            asked.append(question)
            keys = shape["properties"]
            if "topics" in keys:
                return {"topics": [{"at": "0:00", "title": "The start", "about": "It begins."}, {"at": "0:59", "title": "Too late", "about": "Not in the video."}, {"at": "[0:04]", "title": "The end", "about": "It ends."}]}
            if "summary" in keys:
                return {"title": "How to test", "kind": "instruction", "summary": "It shows a test.", "tags": ["Test", "sine"]}
            if "folders" in keys:
                return {"folders": [{"name": "Tests: all", "about": "tests"}]}
            return {"rows": [{"n": n + 1, "folder": "Tests all", "why": "a test"} for n in range(question.count("\n["))]}
        return ask
    return asker


def rest(case) -> None:
    """No job of one test may reach into the next."""
    def end():
        jobs.stop()
        while jobs.busy():
            time.sleep(.05)
        jobs.now = None
    case.addCleanup(end)


WINDOWS = os.name == "nt"
