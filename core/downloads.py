"""WHAT WAS DOWNLOADED, AND WHAT IS KNOWN ABOUT IT (his words 01-01 14:21 and 14:50: "record as much information as it can: why it got it, where it came from, what it was trying to do with it. Not just: can I run this?").
Files the model gets lie in the folder Downloads of the project. They never count as made by the model. Data (tables, texts, web pages, pictures, pdf, and every other text that is no script) may be read and worked with (his word 01-01 23:48); everything that can run, or that has something inside (programs, scripts, installers, archives), only with his yes:
row "Run downloads" under Permissions (do.opened), off as it comes. His yes for good counts for the very bytes: another file under the same name is asked about anew.
Two ways in: the browser (extension/downloads.js, op download) and commands (curl, wget ...; what such a command leaves behind is written down here too). config/downloads.json"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import procs
from .store import JsonStore

FOLDER = "Downloads"
SAFE = {".csv", ".tsv", ".txt", ".md", ".json", ".jsonl", ".xml", ".yaml", ".yml", ".log", ".srt", ".vtt", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".webm", ".mov", ".docx", ".xlsx", ".pptx", ".epub", ".gguf", ".safetensors",
        ".html", ".htm", ".xhtml", ".mhtml", ".css", ".rss", ".atom", ".geojson", ".ndjson", ".ini", ".cfg", ".conf", ".toml", ".tex", ".rst", ".sql", ".ics", ".vcf", ".eml", ".rtf", ".odt", ".ods", ".svg", ".ico", ".tif", ".tiff", ".avif", ".heic", ".aac", ".opus", ".avi", ".m4v", ".ass", ".parquet", ".db", ".sqlite", ".sqlite3", ".ttf", ".otf", ".woff", ".woff2"}
SIGNED = {".exe", ".msi", ".dll", ".ps1", ".msix", ".sys", ".cab"}
MOST, WHOLE = 1000, 3_000_000_000
_lock = threading.RLock()
_new: dict[str, list] = {}                            # chat -> what was not told yet


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "downloads.json", {"rows": []})


def rows(base) -> list[dict]:
    got = _store(base).load().get("rows")
    return [r for r in got if isinstance(r, dict) and r.get("path")] if isinstance(got, list) else []


def listing(base) -> list[dict]:
    return [{**r, "there": Path(r["path"]).exists(), "safe": safe(r["path"])} for r in reversed(rows(base))]


def safe(path) -> bool:
    """Data: nothing in it runs when it is read. A name that says nothing (no ending, or one nobody knows) is looked into: plain text without a first line that starts a program is data."""
    path = Path(str(path))
    kind = path.suffix.lower()
    if kind in SAFE:
        return True
    return kind not in RISKY and kind not in SCRIPTS and _text(path)


def _text(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            start = f.read(4096)
    except OSError:
        return False
    if start.startswith(b"#!") or b"\0" in start:
        return False
    try:
        start.decode("utf-8")
    except UnicodeDecodeError as exc:
        return exc.start > len(start) - 4 and len(start) == 4096      # only the last letter was cut in two
    return True


def of(base, path) -> dict | None:
    wanted = os.path.normcase(str(path))
    return next((r for r in reversed(rows(base)) if os.path.normcase(r["path"]) == wanted), None)


CLONE = re.compile(r"\bgit(?:\.exe)?\s+clone\s+(?:--?[\w-]+(?:[= ]\d+)?\s+)*[\"']?([^\s\"']+)[\"']?(?:\s+[\"']?([^\s\"'&|;]+))?", re.I)
GETS = re.compile(r"\b(?:curl|wget|iwr|Invoke-WebRequest|Start-BitsTransfer|bitsadmin|aria2c)(?:\.exe)?\s", re.I)
RISKY = {".exe", ".msi", ".msix", ".dll", ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".iso", ".jar", ".ps1", ".bat", ".cmd", ".vbs", ".js", ".whl", ".cab", ".scr", ".apk", ".docm", ".xlsm", ".pptm", ".xlsb", ".com", ".pif", ".msc", ".hta", ".lnk", ".url", ".reg", ".inf", ".cpl", ".ocx", ".sys", ".chm", ".vbe", ".jse", ".wsf", ".appx", ".bz2", ".zst", ".deb", ".rpm", ".dmg", ".crx", ".xpi", ".pkl", ".pickle", ".pt", ".pth", ".ckpt", ".joblib"}
SCRIPTS = {".py", ".pyw", ".pyc", ".pyd", ".sh", ".psm1", ".psd1", ".mjs", ".cjs", ".ts", ".pl", ".rb", ".php", ".lua", ".ahk", ".au3", ".so", ".gradle"}
# data, and yet this runs it: a program for scripts gets the file itself as its first thing, a web page is opened, or a copy gets the ending of a program
_RUNS_IT = r"(?:(?<![\w.-])(?:python[\d.]*|py|pythonw|node|deno|bun|ruby|perl|php|bash|sh|wscript|cscript|mshta|rundll32|regsvr32|start|explorer|Start-Process|Invoke-Item|ii|iex|Invoke-Expression)(?:\.exe)?(?:\s+-{1,2}(?!c\b|m\b|e\b)[\w-]+)*|\b(?:powershell|pwsh)(?:\.exe)?\b[^|;&]*?-File|\bcmd(?:\.exe)?\s+/c|(?:^|[;&|])\s*[.&])\s+(?:\"\"\s+)?[\"']?(?:[^\s\"';|&]*[\\/])?"
_TO_PROGRAM = re.compile(r"\b(?:copy|move|ren|rename|cp|mv|xcopy|Copy-Item|Move-Item|Rename-Item|cpi|mi|rni)\b[^|;&]*\.(?:exe|com|bat|cmd|ps1|psm1|vbs|js|hta|py|pyw|sh|msi|dll|scr|lnk|reg)\b[\"']?\s*(?:$|[|;&])", re.I | re.M)


def runs_it(text: str, name: str) -> bool:
    """The command does not read this data, it starts it."""
    word = re.escape(name)
    return bool(re.search(_RUNS_IT + word + r"(?![\w.-])", text, re.I | re.M) or _TO_PROGRAM.search(text) and re.search(rf"(?<![\w.-]){word}(?![\w-])", text, re.I))
READS = re.compile(r"^\s*(?:dir|ls|type|cat|gc|Get-Content|Get-ChildItem|Get-Item|Get-FileHash|Get-AuthenticodeSignature|Select-String|findstr|Test-Path|Measure-Object|git\s+(?:log|status|diff|show))\b[^|;&>]*$", re.I)
RUNS = re.compile(r"\b(?:python\w*|py|node|npm|npx|pnpm|yarn|pip\w*|cargo|go|dotnet|make|cmake|msbuild|java|gradlew?|mvn|powershell|pwsh|cmd|start|Start-Process|bash|sh)\b|\.(?:exe|bat|cmd|ps1|msi|sh|py|js)\b|^\s*[.&]", re.I)


def named(base, text: str, cwd=None) -> list[dict]:
    """What was downloaded and this command would use, more than reading it: a file by its name, a copied git project when something is run in it."""
    if READS.match(text):
        return []
    low, here, out = text.lower().replace("/", "\\"), Path(cwd) if cwd else None, []
    for r in rows(base):
        path = Path(r["path"])
        if r.get("folder"):
            inside = here is not None and (here == path or path in here.parents)
            if RUNS.search(text) and not CLONE.search(text) and (inside or re.search(r"(?<![\w.-])" + re.escape(path.name.lower()) + r"\\", low)):
                out.append(r)
        elif runs_it(text, path.name) if safe(path) else re.search(r"(?<![\w.-])" + re.escape(path.name.lower()) + r"(?![\w-])", low):
            out.append(r)
    return out


def into(root, name: str) -> Path:
    """A free name in the folder Downloads."""
    folder = Path(root) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "download"
    out, n = folder / clean, 1
    while out.exists():
        n += 1
        out = folder / f"{Path(clean).stem} ({n}){Path(clean).suffix}"
    return out


def _run(args: list[str], seconds: float) -> tuple[int, str]:
    try:
        r = subprocess.run(args, capture_output=True, timeout=seconds, stdin=subprocess.DEVNULL, creationflags=procs.QUIET)
        return r.returncode, (r.stdout or b"").decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def look(path: Path) -> dict:
    """What the file itself says: its fingerprint, who signed it, and what Windows Defender finds. Each stays "" when it can not be told."""
    out = {"sha256": "", "signed": "", "defender": ""}
    try:
        if path.stat().st_size <= WHOLE:
            h = hashlib.sha256()
            with path.open("rb") as f:
                while piece := f.read(1 << 20):
                    h.update(piece)
            out["sha256"] = h.hexdigest()
    except OSError:
        return out
    if os.name != "nt":
        return out
    if path.suffix.lower() in SIGNED:
        quoted = str(path).replace("'", "''")
        code, said = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"$s = Get-AuthenticodeSignature -LiteralPath '{quoted}'; \"$($s.Status)|$($s.SignerCertificate.Subject)\""], 30)
        if code == 0 and "|" in said:
            state, who = said.split("|", 1)
            name = re.search(r"CN=\"?([^\",]+)", who)
            out["signed"] = f"signed by {name[1]}, and the signature is right" if state == "Valid" and name else "not signed" if state == "NotSigned" else f"signed, but the signature is NOT in order ({state})"
    tool = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
    if tool.is_file():
        code, _said = _run([str(tool), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"], 120)
        out["defender"] = {0: "Windows Defender found nothing", 2: "WINDOWS DEFENDER SAYS THAT THIS IS DANGEROUS"}.get(code, "")
    return out


def _mark(path: Path, url: str) -> None:
    """Windows' own note that a file comes from the internet: then Windows warns him too."""
    if os.name == "nt":
        try:
            with open(f"{path}:Zone.Identifier", "x", encoding="utf-8") as f:
                f.write(f"[ZoneTransfer]\nZoneId=3\nHostUrl={url[:1500]}\n")
        except OSError:
            pass


def site(base, url: str) -> str:
    """How well known the website is, by his lists."""
    from . import site_lists, site_rules
    try:
        name = site_rules.host(url)
    except ValueError:
        return ""
    got = site_lists.look(base, name)
    if got.bad:
        return f"{name} stands on a warning list"
    return f"{name}, " + (f"number {got.rank:,} of the most visited websites" if got.rank else "on a list of good websites" if got.good else "hardly known") if got.ranked else name


def note(base, path, *, url: str = "", page: str = "", why: str = "", how: str = "", chat: str = "", project=None, job: str = "", parent: str = "") -> dict:
    """Writes one down. how: "the browser" or the command; job: what he had asked for; parent: the download it came out of."""
    path = Path(path)
    _mark(path, url)
    row = {"id": 0, "name": path.name, "path": str(path), "size": path.stat().st_size if path.is_file() else 0, "at": time.time(), "url": url[:2000], "page": page[:2000], "site": site(base, url or page), "why": " ".join(why.split())[:500],
           "how": how[:400], "chat": chat, "project": project, "job": " ".join(job.split())[:400], "parent": parent, "ran": [], "folder": path.is_dir(), **({} if safe(path) or path.is_dir() else look(path))}
    with _lock:
        def put(d):
            old = [r for r in d.get("rows") or [] if os.path.normcase(str(r.get("path"))) != os.path.normcase(str(path))]
            row["id"] = max((int(r.get("id") or 0) for r in d.get("rows") or []), default=0) + 1
            return {"rows": [*old, row][-MOST:]}
        _store(base).change(put)
        if chat:
            _new.setdefault(chat, []).append(row)
    return row


def told(chat: str) -> dict | None:
    """What came since the last look, for the card in the chat and the message on the screen (his word 01-01 15:39: get it, then tell me what it is and why)."""
    with _lock:
        rows = _new.pop(chat, [])
    return {"type": "got", "files": [{"name": r["name"], "path": r["path"], "size": "a whole folder" if r["folder"] else size(r["size"]), "site": r.get("site") or "", "url": r.get("url") or "", "why": r.get("why") or "", "safe": not r["folder"] and safe(r["path"]),
                                       "signed": r.get("signed") or "", "defender": r.get("defender") or ""} for r in rows]} if rows else None


def in_words(got: dict) -> tuple[str, str]:
    """(title, text) of the message on the screen."""
    f, n = got["files"][0], len(got["files"])
    return f"Downloaded: {f['name'][:50]}" + (f" and {n - 1} more" if n > 1 else ""), (f"Why: {f['why']} " if f["why"] else "") + (f"From: {f['site'] or f['url'][:80]}. " if f["site"] or f["url"] else "") + ("" if all(x["safe"] for x in got["files"]) else "It can not run it without your yes.")


def ran(base, ids: list[int], command: str) -> None:
    with _lock:
        _store(base).change(lambda d: {"rows": [{**r, "ran": [*(r.get("ran") or []), [time.time(), command[:300]]][-20:]} if r.get("id") in ids else r for r in d.get("rows") or []]})


def size(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n > 1e9 else f"{n / 1e6:.1f} MB" if n > 1e6 else f"{max(1, n // 1000)} KB"


def story(r: dict) -> str:
    """Everything that is known about it, for the question to him."""
    when = time.strftime("%b %d, %H:%M", time.localtime(r["at"]))
    lines = [f"{r['name']} ({'a whole folder' if r.get('folder') else size(r['size'])}), got {when}", f"From: {r.get('url') or 'not known'}", f"The website: {r['site']}" if r.get("site") else "", f"Found on the page: {r['page']}" if r.get("page") and r["page"] != r.get("url") else "",
             f"Why it got it: {r.get('why') or 'it gave no reason'}", f"You had asked: {r['job']}" if r.get("job") else "", f"Came out of: {r['parent']}" if r.get("parent") else "",
             f"The file: {r['signed']}" if r.get("signed") else "", r.get("defender") or "", f"Was run before: {len(r['ran'])} times" if r.get("ran") else "Was never run until now"]
    return "\n".join(x for x in lines if x)


def after_command(base, command: str, cwd, made: list, **about) -> list[Path]:
    """What a command brought from the internet, or took out of a download (an archive that was unpacked): no files of the model's own. Gives those."""
    out, url = [], next(iter(re.findall(r"https?://[^\s'\"<>|)]+", command)), "")
    if (m := CLONE.search(command)):
        folder = Path(cwd) / (m[2] or re.sub(r"\.git$", "", m[1].rstrip("/\\")).replace("\\", "/").split("/")[-1])
        if folder.is_dir():
            note(base, folder, url=m[1], how=command, **about)
            return [Path(p) for p in made if folder in Path(p).parents]
    from_ = named(base, command, cwd)
    for path in [Path(p) for p in made][:60]:
        if path.is_file() and (GETS.search(command) or from_ or path.suffix.lower() in RISKY and (url or _gets(command, cwd))):
            note(base, path, url=url or (from_[0].get("url") or "" if from_ else ""), how=command, parent=from_[0]["name"] if from_ else "", **about)
            out.append(path)
    return out


def _gets(command: str, cwd) -> bool:
    from . import kinds
    return "download" in kinds.look(command, Path(cwd))[0]


def take(base, root, got: dict, held: dict, **about) -> dict:
    """What the browser brought goes into the project. got: {path, size} of the browser; held: {url, name, page}."""
    src = Path(str(got.get("path") or ""))
    if not src.is_file():
        raise ValueError("The browser says it is done, but the file is not there. Most likely a virus scanner took it away.")
    to = into(root, held.get("name") or src.name)
    shutil.move(str(src), str(to))
    return note(base, to, url=held.get("url") or "", page=held.get("page") or "", how="the browser", **about)
