"""SPEAKING TO THE MODEL (his wish, 12-25 20:56: "all local"): what the microphone heard becomes text on this PC with whisper.cpp. Nothing is sent anywhere, nothing is kept: the sound file goes as soon as it is read.
Runs on the processor, so the graphics card stays free for the model. The program and the listening model are downloaded once, only when he presses the button."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from . import llama_builds as builds
from . import doubts, voice_server

log = logging.getLogger(__name__)
PROGRAM = "whisper-bin-x64.zip"
FROM = "ggerganov/whisper.cpp"                        # the makers' own models on Hugging Face
MODELS = {"small": ("ggml-small.en.bin", 488, "English. A few seconds for a sentence. Good for most. Begin with this one."),
          "base": ("ggml-base.en.bin", 148, "English. Quick, hears more wrong. When Small is too slow."),
          "tiny": ("ggml-tiny.en.bin", 78, "English. The quickest and the least exact."),
          "medium": ("ggml-medium.en-q5_0.bin", 539, "English. Hears more right than Small, about twice as slow."),
          "best": ("ggml-large-v3-turbo-q5_0.bin", 574, "All languages. Names, accents and mumbling. When Small hears you wrong, try this."),
          "turbo8": ("ggml-large-v3-turbo-q8_0.bin", 874, "All languages. The same, a bit more exact, a bit slower."),
          "large": ("ggml-large-v3-q5_0.bin", 1081, "All languages. The most exact, and much slower.")}
TITLES = {"small": "Small", "base": "Base", "tiny": "Tiny", "medium": "Medium", "best": "Large Turbo", "turbo8": "Large Turbo, bigger file", "large": "Large"}
VAD_FROM = "ggml-org/whisper-vad"                     # Silero: hears where somebody speaks, so silence is not turned into invented words; under 1 MB, on the processor
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
last = {"way": ""}                                    # "" = the model was kept loaded; else why not
LONGEST = 600                                         # seconds
SOUNDS = "music|nois|silen|sound|applau|laugh|chuckl|giggl|cough|sigh|typing|click|clears?|clearing|throat|grunt|groan|moan|sniff|sneez|snor|breath|inhal|exhal|gasp|hum|whistl|yawn|burp|hiccup|mumbl|mutter|inaudible|unintelligible|indistinct|beep|buzz|ring|door|footstep|speaking|speaks|crying|sob|scoff|gulp|swallow|smack|knock|bark|wind blow|static|blank"
NOISE = re.compile(r"\[[^\]\n]{0,40}\]|\((?:[a-z ,'-]{0,40}\b(?:" + SOUNDS + r")[a-z ,'-]{0,30})\)|\*[^*\n]{0,10}(?:" + SOUNDS + r")[^*\n]{0,20}\*|\u266a+", re.I)


def home(base) -> Path:
    return Path(base) / "runtime" / "voice"


def folder(base) -> Path:
    """The version in use. The first one is in "program"; an update stands beside it, and use.json names the one that counts (core/updates.py)."""
    try:
        name = str(json.loads((home(base) / "use.json").read_text(encoding="utf-8"))["folder"])
        if re.fullmatch(r"program[\w.-]*", name) and (home(base) / name).is_dir():
            return home(base) / name
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return home(base) / "program"


def exe_in(top: Path) -> Path | None:
    return next((p for n in ("whisper-cli.exe", "whisper-cli") for p in sorted(top.glob(f"**/{n}"))), None)


def program(base) -> Path | None:
    return exe_in(folder(base))


def models(base) -> list[str]:
    return [k for k, (name, _mb, _t) in MODELS.items() if (home(base) / name).is_file()]


def remove(base, model: str) -> None:
    if model in MODELS:
        voice_server.stop()                           # it holds the file
        (home(base) / MODELS[model][0]).unlink(missing_ok=True)


def vad(base) -> Path | None:
    return next(iter(sorted(home(base).glob("ggml-silero-*.bin"), reverse=True)), None)


def status(base) -> dict:
    return {"ready": bool(program(base) and models(base)), "here": models(base), "program": bool(program(base)), "vad": bool(vad(base)), "models": [{"id": k, "title": TITLES[k], "mb": mb, "text": t, "file": name} for k, (name, mb, t) in MODELS.items()],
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


def newest(get=builds._get) -> dict:
    """The newest release that holds the program for Windows. The files are at the releases called b1234, which GitHub calls "pre-release"; the ones called v1.9 have none (seen 12-26)."""
    rows = _json("https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=15", get)
    found = next(((r, a) for r in rows if not r.get("draft") for a in r.get("assets") or [] if a.get("name") == PROGRAM), None)
    if not found:
        raise ValueError("The last releases of whisper.cpp have no program for Windows.")
    r, a = found
    return {"tag": str(r.get("tag_name")), "at": str(r.get("published_at") or ""), "date": str(r.get("published_at") or "")[:10], "page": r.get("html_url") or "",
            "files": [{"name": PROGRAM, "url": a["browser_download_url"], "size": int(a.get("size") or 0), "sha256": str(a.get("digest") or "").removeprefix("sha256:")}]}


def fetch(base, release: dict, to: str = "program", tell=lambda t: None, stop=lambda: False, get=builds._get) -> Path:
    """One release into a folder of its own; a bad one leaves nothing behind."""
    top = home(base)
    work = Path(tempfile.mkdtemp(dir=top, prefix=".new-"))
    try:
        builds._download(release["files"][0], work / PROGRAM, tell, stop, get)
        builds._unpack(work / PROGRAM, work / "program")
        exe = exe_in(work / "program")
        if not exe:
            raise builds.Faulty("There is no whisper-cli in the download.")
        try:
            _run([str(exe), "--help"], 60)
        except ValueError as exc:
            raise builds.Faulty(str(exc)) from exc
        (work / "program" / "from.json").write_text(json.dumps({k: release[k] for k in ("tag", "page", "at")}), encoding="utf-8")
        os.replace(work / "program", top / to)
        return top / to
    finally:
        shutil.rmtree(work, ignore_errors=True)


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
            fetch(base, newest(get), "program", tell, stop, get)
        if not (top / name).is_file():
            row = next((r for r in _json(f"https://huggingface.co/api/models/{FROM}/tree/main", get) if r.get("path") == name), None)
            if not row:
                raise ValueError(f"{name} is not at Hugging Face any more.")
            builds._download({"name": name, "url": f"https://huggingface.co/{FROM}/resolve/main/{name}", "size": int(row.get("size") or 0), "sha256": str((row.get("lfs") or {}).get("oid") or "")}, work / name, tell, stop, get,
                             hosts=("huggingface.co",))
            os.replace(work / name, top / name)
        if not vad(base):
            rows = [r for r in _json(f"https://huggingface.co/api/models/{VAD_FROM}/tree/main", get) if re.fullmatch(r"ggml-silero-v[\d.]+\.bin", str(r.get("path")))]
            if rows:                                  # it works without it too
                row = max(rows, key=lambda r: [int(n) for n in re.findall(r"\d+", r["path"])])
                builds._download({"name": row["path"], "url": f"https://huggingface.co/{VAD_FROM}/resolve/main/{row['path']}", "size": int(row.get("size") or 0), "sha256": str((row.get("lfs") or {}).get("oid") or "")}, work / row["path"], tell, stop, get,
                                 hosts=("huggingface.co",))
                os.replace(work / row["path"], top / row["path"])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(command: list, wait: float) -> str:
    try:
        done = subprocess.run(command, capture_output=True, timeout=wait, cwd=str(Path(command[0]).parent), creationflags=QUIET | voice_server.FIRST)
    except subprocess.TimeoutExpired:
        raise ValueError("Listening took too long. Say less at a time, or choose a smaller voice model.") from None
    except OSError as exc:
        raise ValueError(f"The voice program does not start: {exc}") from exc
    if done.returncode:
        raise ValueError(f"The voice program stopped (code {done.returncode}): {done.stderr.decode('utf-8', 'replace').strip()[-200:] or 'it said nothing. The Microsoft Visual C++ runtime may be missing.'}")
    return done.stdout.decode("utf-8", "replace")


def clean(text: str) -> str:
    """Only what was said: no [BLANK_AUDIO], (music) and the like."""
    return doubts.Heard(" ".join(NOISE.sub(" ", text).split()), getattr(text, "words", ()))


def helps(exe) -> str:
    """What the program says about its own flags; it says it on the stream for errors."""
    done = subprocess.run([str(exe), "--help"], capture_output=True, timeout=60, cwd=str(Path(exe).parent), stdin=subprocess.DEVNULL, creationflags=QUIET)
    return (done.stdout + done.stderr).decode("utf-8", "replace")


_vad_known: dict[str, bool] = {}


def _known(names: str, before: str = "") -> str:
    known = ", ".join(n.strip() for n in re.split(r"[,\n]", names) if n.strip())[:400]
    return " ".join(x for x in (f"{known}." if known else "", before.strip()) if x)


def warm(base, model: str = "") -> None:
    """He is about to speak: the model is loaded on the side."""
    own = home(base) / model if re.fullmatch(r"[\w.-]+\.bin", model) else None
    here = models(base)
    name = own.name if own and own.is_file() else MODELS[model if model in here else here[0]][0] if here else ""
    if name and program(base):
        voice_server.warm(base, home(base) / name, vad(base))


def _more(base, exe, known: str) -> list[str]:
    """Voice detection when it is here and this program knows it, and the names it should know."""
    if str(exe) not in _vad_known:
        try:
            _vad_known[str(exe)] = "--vad-model" in helps(exe)
        except (OSError, subprocess.SubprocessError):
            _vad_known[str(exe)] = False
    return (["--vad", "--vad-model", str(vad(base))] if vad(base) and _vad_known[str(exe)] else []) + (["--prompt", known] if known else [])


def hear(base, sound: bytes, model: str = "", names: str = "", before: str = "", heat: float = 0.0, second: bool = False) -> str:
    """sound: a WAV file, 16 kHz, one channel (the page makes it). heat, second: core/voice_server.py. before: the words he said before his pause, so that the sentence goes on."""
    exe, here = program(base), models(base)
    if re.fullmatch(r"[\w.-]+\.bin", model) and (home(base) / model).is_file():
        here = here or ["small"]
    if not exe or not here:
        raise ValueError("The voice program is not here yet.")
    own = home(base) / model if re.fullmatch(r"[\w.-]+\.bin", model) else None      # a file he put there himself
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
        name = own.name if own and own.is_file() else MODELS[model][0]
        try:                                          # the quick way: the model stays loaded (core/voice_server.py)
            last["way"] = ""
            return clean(voice_server.hear(base, sound, home(base) / name, vad(base), seconds, _known(names, before), heat, second))
        except voice_server.Away as exc:
            last["way"] = f"the slow way ({exc})"
            log.info("listening the old way: %s", exc)
        return clean(_run([str(exe), "-m", str(home(base) / name), "-f", str(file), "-nt", "-np", "-l", "en" if ".en." in name else "auto", "-t", str(max(2, min(8, (os.cpu_count() or 4) // 2))), *_more(base, exe, _known(names, before))], 60 + seconds * 4))
