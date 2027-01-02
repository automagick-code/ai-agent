"""Updates (his design, 12-26): each part has one switch, "update by itself". Once a day the newest version is fetched beside the old one while everything goes on; its --help is compared with his settings; the next start of the app uses it (core/updates_switch.py).
Parts: llama.cpp (official or Unsloth's, each only when it is in use) and whisper.cpp; and ffmpeg when the app got it itself: nothing runs with it all the time, so a new one is used at once. Python, the models and the app itself are only shown. Kept in config/updates.json, which the model's tools can not write."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import engine, llama_builds, llama_same, updates_flags, voice
from .store import JsonStore
from .video import ffmpeg, jobs as video_jobs

NAMES = {"official": "llama.cpp (official)", "unsloth": "llama.cpp (Unsloth)", "whisper": "whisper.cpp (the microphone)", "ffmpeg": "ffmpeg (videos)"}
EMPTY = {"alone": {}, "first": 0, "looked": 0, "found": {}, "error": {}, "later": {}, "bad": {}, "ready": {}, "back": {}, "watch": None, "ours": [], "news": [], "last": 0,
         "keep": 2, "hidden": [], "fit": True}         # core/llama_keep.py: so many of each kind stay, taken off the list; core/engine.py: another llama.cpp by itself when a setting needs it
HEARS = ("-m", "-f", "-nt", "-np", "-l", "-t")        # what core/voice.py starts whisper-cli with


def store(app) -> JsonStore:
    got = getattr(app, "updates_kept", None)
    if got is None:
        got = app.updates_kept = JsonStore(Path(app.base) / "config" / "updates.json", EMPTY)
    return got


def same(a, b) -> bool:
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def number(tag: str) -> int:
    hit = re.match(r"b(\d+)", str(tag))
    return int(hit[1]) if hit else -1


def _dots(tag: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", str(tag))]


def newer(new: dict, now: dict) -> bool:
    """Never an older one: first the number, then (Unsloth gives several the same number) when it came out."""
    if now.get("id") == "ffmpeg":                     # 8.0.1
        return _dots(new["tag"]) > _dots(now["tag"])
    a, b = number(new["tag"]), number(now["tag"])
    if new["tag"] == now["tag"] or a < 0:
        return False
    if a != b:
        return a > b
    at, was = str(new.get("at") or ""), str(now.get("at") or "")
    n = min(len(at), len(was))                        # of an older build only the day is known
    return bool(n) and at[:n] > was[:n]


# ---------- what is here ----------
def pins(app) -> dict[str, str]:
    """model -> the program he chose for it."""
    return dict(app.model_config._data().get(engine.SCOPE) or {})


def parts(app) -> list[dict]:
    """[{id, name, tag, at, exe, folder, files, used}]. used: his starred model runs with it, or a model has it as its own version."""
    default, own, out = app.server_path(), pins(app), []
    main = own.get(app.settings.load().get("starred") or app.server.status().get("key") or "") or default
    rows = [b for b in llama_builds.installed(app.base, default) if b["used"] or any(same(b["exe"], p) for p in own.values())]
    for source in () if llama_same.follows(app.base) else llama_builds.SOURCES:      # Symphony's: it keeps them new
        mine = sorted((b for b in rows if b["source"] == source and number(b["tag"]) >= 0), key=lambda b: (same(b["exe"], main), number(b["tag"]), b["at"]))
        if mine:
            out.append({**mine[-1], "id": source, "name": NAMES[source], "used": any(same(mine[-1]["exe"], x) for x in (main, *own.values()))})
    exe = voice.program(app.base)
    if exe:
        try:
            kept = json.loads((voice.folder(app.base) / "from.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        out.append({"id": "whisper", "name": NAMES["whisper"], "tag": str(kept.get("tag") or "unknown"), "at": str(kept.get("at") or ""), "exe": str(exe), "folder": str(voice.folder(app.base)), "files": [], "used": True})
    if (film := ffmpeg.status(app.base))["own"]:
        out.append({"id": "ffmpeg", "name": NAMES["ffmpeg"], "tag": film["tag"] or "unknown", "at": "", "exe": film["path"], "folder": str(ffmpeg.home(app.base)), "files": [], "used": True})
    return out


def part(app, id_: str) -> dict:
    found = next((p for p in parts(app) if p["id"] == id_), None)
    if not found:
        raise ValueError("That part is not here any more.")
    return found


def shown(app) -> list[dict]:
    """Only to look at: the app never changes these by itself."""
    root, code = Path(app.base), "unknown"
    try:
        head = (root / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            loose, packed = root / ".git" / head[5:], root / ".git" / "packed-refs"
            head = loose.read_text(encoding="utf-8").strip() if loose.is_file() else next(x.split()[0] for x in packed.read_text(encoding="utf-8").splitlines() if x.endswith(" " + head[5:]))
        code = head[:7]
    except (OSError, StopIteration):
        pass
    return [{"name": "Python of this app", "now": sys.version.split()[0]}, {"name": "This app", "now": code}, {"name": "Models", "now": f"{len(app.get_scan().get('models', []))} here"}]


# ---------- what is new ----------
def alone(d: dict, p: dict) -> bool:
    """His switch; as it comes: yes for what he uses, no for a llama.cpp that is only here."""
    return d["alone"].get(p["id"], p["used"]) is True


def open_(d: dict, p: dict) -> dict | None:
    """The newer version of this part, unless it did not work or waits for the next start already."""
    new = d["found"].get(p["id"])
    return new if new and newer(new, p) and new["tag"] not in d["bad"].get(p["id"], {}) and (d["ready"].get(p["id"]) or {}).get("tag") != new["tag"] else None


def look(app) -> None:
    """Asks the release pages. Only reads."""
    found, wrong = {}, {}
    for p in parts(app):
        try:
            found[p["id"]] = {"whisper": voice, "ffmpeg": ffmpeg}[p["id"]].newest(llama_builds._get) if p["id"] in ("whisper", "ffmpeg") else llama_builds.newest(p["id"], None, p)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            wrong[p["id"]] = str(exc)[:300]
    store(app).change(lambda d: {"found": {**d["found"], **found}, "error": wrong, "looked": time.time()})
    d = store(app).load()
    for p in parts(app):
        if not alone(d, p) and open_(d, p):
            say(app, f"{p['name']} {d['found'][p['id']]['tag']} is out. You have {p['tag']}.", part=p["id"], get=True)


def say(app, text: str, **more) -> None:
    """The line on the page. The same one is not said twice."""
    def add(d):
        if any(n["text"] == text for n in d["news"]):
            return {}
        return {"last": d["last"] + 1, "news": [*d["news"], {"id": d["last"] + 1, "at": time.time(), "text": text, "seen": False, **more}][-30:]}
    store(app).change(add)


def bad(app, id_: str, tag: str, why: str) -> None:
    """This version is not taken again by itself."""
    store(app).change(lambda d: {"bad": {**d["bad"], id_: dict(list({**d["bad"].get(id_, {}), tag: why}.items())[-20:])}, "ready": {k: v for k, v in d["ready"].items() if k != id_ or v["tag"] != tag}})


# ---------- fetching ----------
def fetch(app, id_: str, tell=lambda t: None) -> bool:
    """Beside the old one, for the next start of the app. Nothing that runs is touched. True when it is here."""
    p, box = part(app, id_), store(app)
    new = open_(box.load(), p)
    if not new:
        return False
    tag, name = new["tag"], p["name"]
    try:
        if id_ == "ffmpeg":
            if video_jobs.busy():
                raise ValueError("a video is being worked on right now")
            tag = ffmpeg.install(app.base, lambda t: tell(f"{name}: {t}"), get=llama_builds._get)
            say(app, f"{name} was updated from {p['tag']} to {tag}.", part=id_)
            return True
        got = _get(app, p, new, lambda t: tell(f"{name} {tag}: {t}"))
        why = _wrong(app, p, got["exe"])
        if why:
            raise llama_builds.Faulty(why)
        box.change(lambda d: {"ready": {**d["ready"], id_: {"tag": tag, "at": new.get("at", ""), "exe": got["exe"], "folder": got["folder"]}}})
        return True
    except llama_builds.Faulty as exc:
        bad(app, id_, tag, str(exc))
        say(app, f"{name} {tag} was not taken: {str(exc).rstrip('.')}. You keep {p['tag']}.")
    except (ValueError, OSError) as exc:              # no net, no room: not its fault
        box.change(lambda d: {"later": {**d["later"], id_: time.time() + 86400}})
        say(app, f"{name} {tag} could not be fetched: {str(exc).rstrip('.')}. The app tries again tomorrow.")
    return False


def _get(app, p: dict, new: dict, tell) -> dict:
    ours = lambda folder: store(app).change(lambda d: {"ours": [*d["ours"], str(folder)]})   # noqa: E731
    if p["id"] == "whisper":
        folder = voice.home(app.base) / f"program-{new['tag']}"
        if not voice.exe_in(folder):
            voice.fetch(app.base, new, folder.name, tell, get=llama_builds._get)
            ours(folder)
        return {"exe": str(voice.exe_in(folder)), "folder": str(folder)}
    here = next((b for b in llama_builds.installed(app.base) if b["source"] == p["id"] and b["tag"] == new["tag"]), None)
    if not here:
        here = llama_builds.install(app.base, new, tell)
        ours(here["folder"])
    return here


def _wrong(app, p: dict, exe: str) -> str:
    """"" or why it can not be used here at all. Asked with --help and --list-devices only; no model is loaded."""
    if p["id"] == "whisper":
        try:
            said = voice.helps(exe)
        except (OSError, subprocess.SubprocessError) as exc:
            return f"it does not start: {exc}"
        lost = [f for f in HEARS if not re.search(rf"(?<![\w-]){f}(?![\w-])", said)]
        return f"the app needs {', '.join(lost)}, and this version does not have it" if lost else ""
    try:
        return updates_flags.needed(updates_flags.specs(app, exe)) or engine.usable(app, exe)      # 12-25: a build came without NVIDIA's files and left the card alone
    except ValueError as exc:
        return str(exc)
