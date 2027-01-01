"""NEW VERSIONS OF THE APP ITSELF, for the copy he uses. There is one branch on GitHub, master (his word 12-31 20:17; until 0.47 a second one, "release", held what was ready), and what stands there is ready; version.json in it says the number and what is new.
Fetched on his click (or by itself, when he switched that on) into versions/, looked over, and put in place by start.py at the next start. If it does not start, start.py puts the old one back.
Only files of the program are changed: never settings, chats, projects, models or logs."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

from . import which_copy
from .store import JsonStore

REPO = "automagick-code/ai-agent"
KEEP = {"config", "logs", "cache", "Models", "runtime", "python3152", "Chats", "Projects", "versions", "backups", "trials", "archive", "research", ".git"}      # never touched
MOST = 60_000_000
PAUSE = 2
EMPTY = {"ready": None, "back": None, "bad": {}, "found": None, "looked": 0, "alone": False, "said": "", "size": 1_900_000}      # size: of the last download, so that the page can show how far this one is


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "self_update.json", EMPTY)


def _get(url: str, most: int = 2_000_000) -> bytes:
    """GitHub hangs up now and then ("forcibly closed by the remote host", his PC 12-26 21:50): again after a moment, then by its other door."""
    other = {"https://raw.githubusercontent.com/": f"https://api.github.com/repos/{REPO}/contents/version.json?ref=master", "https://codeload.github.com/": f"https://api.github.com/repos/{REPO}/zipball/master"}
    ways = [url, url, *(o for start, o in other.items() if url.startswith(start)), url]
    for n, way in enumerate(ways):
        try:
            return _once(way, most)
        except OSError as exc:
            if n == len(ways) - 1:
                raise ValueError(f"GitHub could not be reached, {len(ways)} tries. Try again in a few minutes. ({exc})") from exc
            time.sleep(PAUSE * (n + 1))


loaded = [0]                                          # bytes of the download that runs, for the page


def _once(url: str, most: int) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Symphony", "Accept": "application/vnd.github.raw+json, */*"}), timeout=60) as r:
        data, loaded[0] = b"", 0
        while len(data) <= most and (part := r.read(65_536)):
            data += part
            loaded[0] = len(data)
    if len(data) > most:
        raise ValueError("That is larger than it should be.")
    return data


def number(text) -> tuple:
    hit = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text).strip())
    return tuple(map(int, hit.groups())) if hit else ()


def past(told: dict) -> list[dict]:
    """[{"version", "news"}] of the versions before, the newest first."""
    return [{"version": str(p["version"]), "news": [str(n)[:300] for n in p.get("news") or []][:20]} for p in told.get("past") or [] if isinstance(p, dict) and number(p.get("version"))][:40]


def look(base, get=_get) -> dict | None:
    """The newest version there is, when it is newer than this one."""
    told, found = json.loads(get(f"https://raw.githubusercontent.com/{REPO}/master/version.json")), None
    if number(told.get("version")) > number(which_copy.version(base)["version"]):
        found = {"version": str(told["version"]).strip(), "news": [str(n)[:300] for n in told.get("news", [])][:20]}
        if between := [p for p in past(told) if number(p["version"]) > number(which_copy.version(base)["version"])]:
            found["past"] = between                   # versions he skipped
    store(base).update(found=found, looked=time.time(), said="")
    return found


def files(folder: Path) -> list[str]:
    """The program's files, without what is his."""
    out = []
    for path in sorted(Path(folder).rglob("*")):
        rel = path.relative_to(folder)
        if path.is_file() and rel.parts[0] not in KEEP and "__pycache__" not in rel.parts and rel.as_posix() not in ("extension/key.js", "extension/pair.json"):
            out.append(rel.as_posix())
    return out


def fetch(base, version: str, get=_get) -> Path:
    """Beside the program, unpacked and looked over: every Python file can be read, the main ones are there."""
    if not number(version):
        raise ValueError("That is no version.")
    top = Path(base) / "versions"
    new, temp = top / version, top / f"{version}.part"
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True)
    whole = get(f"https://codeload.github.com/{REPO}/zip/refs/heads/master", MOST)
    store(base).update(size=len(whole))
    with zipfile.ZipFile(io.BytesIO(whole)) as z:
        for item in z.infolist():
            parts = Path(item.filename.replace("\\", "/")).parts[1:]      # the first one is the folder GitHub adds
            if item.is_dir() or not parts:
                continue
            if ".." in parts or parts[0] in KEEP or ":" in item.filename:
                raise ValueError(f"There is a file in it that does not belong there: {item.filename}")
            to = temp.joinpath(*parts)
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(z.read(item))
    for name in files(temp):
        if name.endswith(".py"):
            compile((temp / name).read_bytes(), name, "exec")
    if which_copy.version(temp)["version"] != version or not all((temp / n).is_file() for n in ("main.py", "start.py", "core/app.py", "static/index.html")):
        raise ValueError("The download is not whole, or it is another version by now. Look again.")
    shutil.rmtree(new, ignore_errors=True)
    os.replace(temp, new)
    store(base).update(ready=version, said="")
    return new


def put(base, new: Path, old: Path) -> None:
    """The program's files become those of the folder new. What was there goes to the folder old. Goes something wrong: all of it back."""
    base = Path(base)
    now, coming, done = set(files(base)), files(new), []
    if not old.is_dir():                              # whole or not at all
        temp = old.with_name(old.name + ".part")
        shutil.rmtree(temp, ignore_errors=True)
        for name in now:
            (temp / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(base / name, temp / name)
        os.replace(temp, old)
    try:
        for name in coming:
            if (base / name).is_file() and (base / name).stat().st_size == (new / name).stat().st_size and (base / name).read_bytes() == (new / name).read_bytes():
                continue
            done.append(name)
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            half = base / f"{name}.new"
            shutil.copy2(new / name, half)
            os.replace(half, base / name)
        for name in now - set(coming):
            done.append(name)
            (base / name).unlink()
    except OSError:
        for name in done:
            if (old / name).is_file():
                shutil.copy2(old / name, base / name)
            else:
                (base / name).unlink(missing_ok=True)
        raise


def at_start(base) -> str:
    """Called by start.py while nothing of the app runs. The version that was put in place, or ""."""
    box = store(base)
    want, now = box.load()["ready"], which_copy.version(base)["version"]
    if not want or which_copy.workshop(base):
        return ""
    new = Path(base) / "versions" / want
    box.update(ready=None)
    if want == now or not (new / "main.py").is_file():
        return ""
    put(base, new, Path(base) / "versions" / now)
    box.update(back=now, said=f"Symphony {want} is here now.")
    return want


def sweep(base) -> None:
    """Folders of the program that an update left empty (agent_memory, 12-27): only when nothing but Python's own cache is in them."""
    for name in ("agent_memory",):
        folder = Path(base) / name
        if folder.is_dir() and all("__pycache__" in p.parts for p in folder.rglob("*")):
            shutil.rmtree(folder, ignore_errors=True)


def undo(base, version: str, why: str) -> None:
    """It did not start: the one before comes back."""
    box, back = store(base), store(base).load()["back"]
    put(base, Path(base) / "versions" / back, Path(base) / "versions" / version)
    box.change(lambda d: {"bad": {**d["bad"], version: why[:300]}, "back": None, "said": f"Symphony {version} did not start, so {back} is back: {why[:200]}"})


def go_back(base) -> str:
    """His click: the version before is used from the next start on."""
    back = store(base).load()["back"]
    if not back or not (Path(base) / "versions" / back / "main.py").is_file():
        raise ValueError("There is no version to go back to.")
    store(base).update(ready=back)
    return back


def view(base) -> dict:
    d, now = store(base).load(), which_copy.version(base)
    found = d["found"] if d["found"] and number(d["found"]["version"]) > number(now["version"]) else None
    return {"bytes": loaded[0], "size": d["size"], "now": now["version"], "news": now.get("news", []), "past": past(now), "found": found, "bad": d["bad"].get((found or {}).get("version"), ""), "ready": d["ready"], "back": d["back"], "alone": d["alone"], "looked": d["looked"], "said": d["said"], "loaded": round(loaded[0] / 1e6, 1), "workshop": which_copy.workshop(base)}
