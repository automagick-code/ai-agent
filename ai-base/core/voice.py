"""SPEAKING TO THE MODEL (his wish, 12-25 20:56: "all local"): what the microphone heard becomes text on this PC with whisper.cpp. Nothing is sent anywhere, nothing is kept: the sound file goes as soon as it is read.
Runs on the processor, so the graphics card stays free for the model. The program and the listening model are downloaded once, only when he presses the button."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from . import llama_builds as builds

PROGRAM = "whisper-bin-x64.zip"
FROM = "ggerganov/whisper.cpp"                        # the makers' own models on Hugging Face
MODELS = {"small": ("ggml-small.en.bin", 488, "English. A few seconds for a sentence. Good for most."),
          "base": ("ggml-base.en.bin", 148, "English. Fastest, hears more wrong."),
          "best": ("ggml-large-v3-turbo-q5_0.bin", 574, "All languages. Hears best, slower.")}
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LONGEST = 600                                         # seconds
NOISE = re.compile(r"\[[^\]\n]{0,40}\]|\((?:[a-z ]{0,30}(?:music|noise|silence|sound|applause|laugh|cough|sigh|typing|click)[a-z ]{0,20})\)|\u266a+", re.I)


def home(base) -> Path:
    return builds.home(base) / "voice"


def program(base) -> Path | None:
    return next((p for n in ("whisper-cli.exe", "whisper-cli") for p in sorted(home(base).glob(f"program/**/{n}"))), None)


def models(base) -> list[str]:
    return [k for k, (name, _mb, _t) in MODELS.items() if (home(base) / name).is_file()]


def status(base) -> dict:
    return {"ready": bool(program(base) and models(base)), "here": models(base), "program": bool(program(base)), "models": [{"id": k, "mb": mb, "text": t, "file": name} for k, (name, mb, t) in MODELS.items()],
            "from": {"program": "github.com/ggml-org/whisper.cpp", "model": f"huggingface.co/{FROM}"}}


def _json(url: str, get):
    for n in range(builds.TRIES):
        try:
            with get(url, {"Accept": "application/json"}) as r:
                return json.loads(r.read())
        except OSError as exc:                        # hung up: once more
            if n == builds.TRIES - 1:
                raise ValueError(f"{url.split('/')[2]} could not be reached: {exc}") from exc
            time.sleep(builds.PAUSE)


def install(base, model: str, tell=lambda t: None, stop=lambda: False, get=builds._get) -> None:
    """The program from GitHub, the model from Hugging Face; both are checked against the fingerprints these sites list."""
    if model not in MODELS:
        raise ValueError("There is no such voice model.")
    top, name = home(base), MODELS[model][0]
    top.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(top).free < 2_000_000_000:
        raise ValueError("Not enough room on the disk: 2 GB must be free.")
    work = Path(tempfile.mkdtemp(dir=top, prefix=".new-"))
    try:
        if not program(base):
            tell("Looking for the newest whisper.cpp")
            rows = _json("https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=15", get)
            found = next(((r, a) for r in rows if not r.get("draft") and not r.get("prerelease") for a in r.get("assets") or [] if a.get("name") == PROGRAM), None)
            if not found:
                raise ValueError("The last releases of whisper.cpp have no program for Windows.")
            release, a = found
            builds._download({"name": PROGRAM, "url": a["browser_download_url"], "size": int(a.get("size") or 0), "sha256": str(a.get("digest") or "").removeprefix("sha256:")}, work / PROGRAM, tell, stop, get)
            builds._unpack(work / PROGRAM, work / "program")
            exe = next((p for p in (work / "program").rglob("whisper-cli*") if p.is_file()), None)
            if not exe:
                raise ValueError("There is no whisper-cli in the download.")
            _run([str(exe), "--help"], 60)
            (work / "program" / "from.json").write_text(json.dumps({"tag": release.get("tag_name"), "page": release.get("html_url")}), encoding="utf-8")
            os.replace(work / "program", top / "program")
        if not (top / name).is_file():
            row = next((r for r in _json(f"https://huggingface.co/api/models/{FROM}/tree/main", get) if r.get("path") == name), None)
            if not row:
                raise ValueError(f"{name} is not at Hugging Face any more.")
            builds._download({"name": name, "url": f"https://huggingface.co/{FROM}/resolve/main/{name}", "size": int(row.get("size") or 0), "sha256": str((row.get("lfs") or {}).get("oid") or "")}, work / name, tell, stop, get,
                             hosts=("huggingface.co",))
            os.replace(work / name, top / name)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(command: list, wait: float) -> str:
    try:
        done = subprocess.run(command, capture_output=True, timeout=wait, cwd=str(Path(command[0]).parent), creationflags=QUIET)
    except subprocess.TimeoutExpired:
        raise ValueError("Listening took too long. Say less at a time, or choose a smaller voice model.") from None
    except OSError as exc:
        raise ValueError(f"The voice program does not start: {exc}") from exc
    if done.returncode:
        raise ValueError(f"The voice program stopped (code {done.returncode}): {done.stderr.decode('utf-8', 'replace').strip()[-200:] or 'it said nothing. The Microsoft Visual C++ runtime may be missing.'}")
    return done.stdout.decode("utf-8", "replace")


def clean(text: str) -> str:
    """Only what was said: no [BLANK_AUDIO], (music) and the like."""
    return " ".join(NOISE.sub(" ", text).split())


def hear(base, sound: bytes, model: str = "") -> str:
    """sound: a WAV file, 16 kHz, one channel (the page makes it)."""
    exe, here = program(base), models(base)
    if not exe or not here:
        raise ValueError("The voice program is not here yet.")
    model = model if model in here else here[0]
    with tempfile.TemporaryDirectory(dir=home(base), prefix=".heard-", ignore_cleanup_errors=True) as d:
        file = Path(d) / "a.wav"
        file.write_bytes(sound)
        try:
            with wave.open(str(file)) as w:
                seconds = w.getnframes() / w.getframerate()
                ok = w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        except (wave.Error, EOFError, ZeroDivisionError):
            ok, seconds = False, 0
        if not ok:
            raise ValueError("The sound could not be read.")
        if seconds > LONGEST:
            raise ValueError(f"That was longer than {LONGEST // 60} minutes.")
        name = MODELS[model][0]
        return clean(_run([str(exe), "-m", str(home(base) / name), "-f", str(file), "-nt", "-np", "-l", "en" if ".en." in name else "auto", "-t", str(max(2, min(8, (os.cpu_count() or 4) // 2)))], 60 + seconds * 4))
