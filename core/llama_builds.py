"""llama.cpp from inside the app: which builds are here, what is new, download one next to the others, check our saved settings against it, switch, go
back. The official builds (ggml-org) and Unsloth's fork. Nothing is overwritten; nothing here switches by itself (that is core/updates.py)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import flagcheck, llama_same

SOURCES = {"official": ("ggml-org/llama.cpp", "the official build"), "unsloth": ("unslothai/llama.cpp", "Unsloth's build (their newest changes, sometimes before the official one)")}
_QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_BYTES = 3_000_000_000


class Faulty(ValueError):
    """The download itself is no good (not: no net, no room). The same version is not fetched again by itself."""


TRIES, PAUSE = 5, 2                                 # so often it goes on after a broken connection; seconds before that


def home(base) -> Path:
    """Where the versions lie: the folder he chose, in the workshop Symphony's, else runtime. Voices and ffmpeg always stay in runtime."""
    return Path(llama_same.chosen(base) or llama_same.follows(base).get("folder") or Path(base) / "runtime")


def exe_in(folder: Path) -> Path | None:
    return next((p for n in ("llama-server.exe", "llama-server") for p in [*folder.glob(n), *folder.glob("*/" + n), *folder.glob("*/*/" + n)]), None)


def hidden(base) -> list[str]:
    """What he took off the list (core/llama_keep.py)."""
    try:
        return [os.path.normcase(os.path.abspath(x)) for x in json.loads((Path(base) / "config" / "updates.json").read_text(encoding="utf-8")).get("hidden") or []]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def installed(base, current: str = "") -> list[dict]:
    """Every build in runtime/: its folder, name, source, whether it is the one in use."""
    out, root, off = [], home(base), hidden(base)
    for folder in sorted(root.glob("llama.cpp*")) if root.is_dir() else []:
        exe = exe_in(folder) if folder.is_dir() else None
        used = bool(exe and current) and Path(current).resolve() == exe.resolve()
        if not exe or not used and os.path.normcase(os.path.abspath(exe)) in off:
            continue
        info = {}
        try:
            info = json.loads((folder / "build.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            try:
                hit = re.search(r"build `(b\d+)`", (folder / "RUNTIME_SOURCE.md").read_text(encoding="utf-8"))
                info = {"tag": hit[1], "source": "official"} if hit else {}
            except OSError:
                pass
        out.append({"folder": str(folder), "exe": str(exe), "tag": info.get("tag", "unknown"), "source": info.get("source", ""), "at": info.get("at") or info.get("date") or "", "files": info.get("files") or [], "page": info.get("page") or "", "used": used})
    return out


def who_has(base, current: str, flags: list[str]) -> str:
    """The model's page starts llama-server with flags that the one in use does not have: which program has them? "" = nothing missing."""
    if not flags:
        return ""
    named, able = " ".join(flags), []
    for b in installed(base, current):
        if not b["used"]:
            try:
                specs = flagcheck.known([b["exe"]], str(Path(b["exe"]).parent), Path(base) / "config")[0]
            except Exception:                         # a build that does not start has nothing to offer
                continue
            if all(flagcheck._norm(f) in specs for f in flags):
                able.append(f"{'Unsloth' if b['source'] == 'unsloth' else 'official'} {b['tag']}")
    return f"The page starts llama-server with {named}. The llama.cpp in use does not have {'it' if len(flags) == 1 else 'all of these'}. " + (
        f"The build {' and the build '.join(able)} on this PC has: choose it above under llama.cpp version." if able else
        "No other build on this PC has it either. Under General, Updates, you can get the newest official build and Unsloth's own build.")


def _get(url: str, headers=None):
    got = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "local-agent", **(headers or {})}), timeout=60)
    if url.startswith("https:") and not got.url.startswith("https:"):      # sent on to an open connection
        got.close()
        raise ValueError(f"{url.split('/')[2]} sent it on to an address without https. Not taken.")
    return got


def pick(assets: list[dict], cuda: str = "12") -> list[dict]:
    """The files for Windows x64 with CUDA of one release: the program, and the CUDA runtime when it is a file of its own."""
    def fits(a, runtime):
        n = str(a.get("name") or "").lower()
        return n.endswith(".zip") and "win" in n and "arm64" not in n and re.search(rf"cu(?:da)?[-_]?{cuda}(?:\.\d+)?(?!\d)", n) and n.startswith("cudart") == runtime
    main = sorted((a for a in assets if fits(a, False)), key=lambda a: len(a["name"]))
    extra = [a for a in assets if fits(a, True)]
    if not main:
        return []
    version = re.search(r"cu(?:da)?[-_]?(\d+(?:\.\d+)?)", main[0]["name"].lower())
    same = [a for a in extra if version and version[1] in a["name"]] or extra
    return [main[0], *same[:1]]


def like(assets: list[dict], tag: str, build: dict) -> list[dict]:
    """The same kind of file as the build that is here ("...-cuda12-newer.zip"), else the usual choice."""
    names = [f["name"].replace(build["tag"], tag) for f in build.get("files") or []]
    same = [a for n in names for a in assets if a.get("name") == n]
    return same if names and len(same) == len(names) else pick(assets)


def newest(source: str, get=None, build: dict | None = None) -> dict:
    """{tag, date, at, files: [{name, url, size, sha256}], page}: the newest release that has the Windows CUDA files. build: the one here, whose kind of file is wanted."""
    repo = SOURCES[source][0]
    try:
        with (get or _get)(f"https://api.github.com/repos/{repo}/releases?per_page=15", {"Accept": "application/vnd.github+json"}) as r:
            rows = json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise ValueError("GitHub does not answer right now (too many questions from this address?). Try again in an hour." if exc.code in (403, 429) else f"GitHub answered: HTTP {exc.code}") from exc
    except OSError as exc:
        raise ValueError(f"GitHub could not be reached: {exc}") from exc
    for r in rows:
        files = like(r.get("assets") or [], r["tag_name"], build or {})
        if files and not r.get("draft"):
            return {"source": source, "tag": r["tag_name"], "date": str(r.get("published_at") or "")[:10], "at": str(r.get("published_at") or ""), "page": r.get("html_url", ""),
                    "files": [{"name": a["name"], "url": a["browser_download_url"], "size": int(a.get("size") or 0), "sha256": str(a.get("digest") or "").removeprefix("sha256:")} for a in files]}
    raise ValueError(f"None of the last releases of {repo} has the Windows files for an NVIDIA card.")


def _download(file: dict, to: Path, tell, stop, get=None, hosts=("github.com",)) -> None:
    if not any(file["url"].startswith(f"https://{h}/") for h in hosts):
        raise ValueError(f"Not from {hosts[0]}: {file['url']}")
    seen, mark, tries = 0, hashlib.sha256(), 0
    with to.open("wb") as out:
        while True:
            try:                                      # a site hangs up now and then (his voice download, 12-25 23:12): go on where it stopped
                with (get or _get)(file["url"], {"Range": f"bytes={seen}-"} if seen else None) as r:
                    if seen and getattr(r, "status", 200) != 206:      # it can not go on in the middle: from the beginning
                        seen, mark = 0, hashlib.sha256()
                        out.seek(0)
                        out.truncate()
                    while True:
                        if stop():
                            raise ValueError("Stopped. Nothing was changed.")
                        part = r.read(1 << 20)
                        if not part:
                            break
                        seen += len(part)
                        if seen > MAX_BYTES:
                            raise ValueError(f"{file['name']} is far bigger than expected.")
                        mark.update(part)
                        out.write(part)
                        tell(f"Downloading {file['name']}: {seen // 1_000_000} of {file['size'] // 1_000_000} MB")
                if not file["size"] or seen >= file["size"] or tries >= TRIES:
                    break
            except urllib.error.HTTPError:
                raise
            except OSError as exc:
                if tries >= TRIES:
                    raise ValueError(f"The connection broke {tries + 1} times ({exc}). Try again later.") from exc
            tries += 1
            tell(f"The connection broke, trying again ({tries} of {TRIES})")
            time.sleep(PAUSE * tries)
    if file["size"] and seen != file["size"]:
        raise ValueError(f"{file['name']} came only in part ({seen} of {file['size']} bytes). Try again.")
    if file["sha256"] and mark.hexdigest() != file["sha256"]:
        raise Faulty(f"{file['name']} is not the file GitHub lists (its fingerprint differs). It was thrown away.")


def _unpack(zip_path: Path, to: Path) -> None:
    try:
        with zipfile.ZipFile(zip_path) as z:
            for name in z.namelist():                 # nothing may land outside the folder
                if (to / name).resolve() != to.resolve() and to.resolve() not in (to / name).resolve().parents:
                    raise Faulty(f"{zip_path.name} holds a path that leads outside: {name}")
            z.extractall(to)
    except zipfile.BadZipFile as exc:
        raise Faulty(f"{zip_path.name} can not be unpacked: {exc}") from exc


def starts(exe: Path) -> str:
    """What the program says about its version; raises when it does not run."""
    try:
        done = subprocess.run([str(exe), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=str(exe.parent), creationflags=_QUIET)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Faulty(f"The new llama-server does not start: {exc}") from exc
    said = (done.stdout + done.stderr).strip()
    if done.returncode or not re.search(r"version|build", said, re.I):
        raise Faulty(f"The new llama-server does not start (exit code {done.returncode}): {said[-300:]}")
    return next((l.strip() for l in said.splitlines() if re.search(r"version", l, re.I)), said.splitlines()[0])[:200]


def install(base, release: dict, tell=lambda t: None, stop=lambda: False, get=None, check=starts) -> dict:
    """Downloads into a folder of its own and tries it. A failed one leaves nothing behind."""
    root = home(base)
    root.mkdir(parents=True, exist_ok=True)
    tag = re.sub(r"[^\w.-]", "_", release["tag"])
    folder = root / f"llama.cpp-{release['source']}-{tag}"
    if exe_in(folder) if folder.is_dir() else None:
        raise ValueError(f"{release['tag']} is here already.")
    need = sum(f["size"] for f in release["files"]) * 4
    if need and shutil.disk_usage(root).free < need:
        raise ValueError(f"Not enough room on the disk: about {need // 1_000_000_000 + 1} GB are needed.")
    work = root / f".new-{tag}"
    shutil.rmtree(work, ignore_errors=True)
    (work / "files").mkdir(parents=True)
    try:
        for file in release["files"]:
            _download(file, work / file["name"], tell, stop, get)
            tell(f"Unpacking {file['name']}")
            _unpack(work / file["name"], work / "files")
        exe = exe_in(work / "files")
        if not exe:
            raise Faulty("There is no llama-server in the download.")
        for dll in [p for p in (work / "files").rglob("*.dll") if p.parent != exe.parent and not (exe.parent / p.name).exists()]:
            shutil.copy2(dll, exe.parent / dll.name)  # the CUDA files must stand next to the program
        tell("Trying it")
        said = check(exe)
        (work / "files" / "build.json").write_text(json.dumps({"tag": release["tag"], "source": release["source"], "page": release["page"], "date": release["date"], "at": release.get("at", ""), "says": said,
                                                                 "files": [{k: f[k] for k in ("name", "sha256")} for f in release["files"]],
                                                                 "checked": all(f["sha256"] for f in release["files"])}, indent=1), encoding="utf-8")
        (work / "files").replace(folder)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return next(b for b in installed(base) if Path(b["folder"]) == folder)
