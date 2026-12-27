"""WHAT IS THERE TWICE (any kind of file, needs no ffmpeg). Same size -> same fingerprint of three small parts -> same fingerprint of the whole file: only then two files are called identical.
What was read is kept in shelf.py by path, size and date: a second look, or going on after Stop, reads only what is new. Nothing is ever deleted here."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import time
from pathlib import Path

from . import ffmpeg, shelf, twins, walk

PIECE = 1 << 20
_COPY = re.compile(r"\bcop(?:y|ies)\b|\bkopie\b|\bcopia\b|\(\d{1,2}\)|\bbackups?\b|\bold\b|\bduplicates?\b|\bnew folder\b", re.I)


def mark(path: str, size: int) -> str:
    """A fingerprint of the beginning, the middle and the end (3 MB): quick, also for 50 GB."""
    m = hashlib.sha256(str(size).encode())
    with open(walk.long(path), "rb") as f:
        for at in sorted({0, max(0, size // 2 - PIECE // 2), max(0, size - PIECE)}):
            f.seek(at)
            m.update(f.read(PIECE))
    return m.hexdigest()


def whole(path: str, stop, read=lambda n: None) -> str:
    m = hashlib.sha256()
    with open(walk.long(path), "rb") as f:
        while part := f.read(8 * PIECE):
            if stop():
                raise ffmpeg.Stopped("Stopped.")
            m.update(part)
            read(len(part))
    return m.hexdigest()


def identity(base, path) -> str:
    """The name under which a video is known: its content, not its place."""
    text, st = str(path), Path(walk.long(path)).stat()
    with shelf.door(base) as c:
        have = shelf.known(c, text, st.st_size, st.st_mtime_ns)
    if not have.get("part"):
        have = {"part": mark(text, st.st_size), "full": ""}
        with shelf.door(base) as c:
            shelf.note(c, text, st.st_size, st.st_mtime_ns, have["part"], "")
    return f"{st.st_size:x}-{have['part'][:16]}"


def current(base, path: str, stop=lambda: False) -> str:
    """The fingerprint of the whole file as it is now; read again only when size or date changed."""
    st = Path(walk.long(path)).stat()
    with shelf.door(base) as c:
        have = shelf.known(c, path, st.st_size, st.st_mtime_ns)
    return have.get("full") or whole(path, stop)


def rank(path: str, born: float = 0) -> tuple:
    """Which one looks like the original: no "copy" in its path, fewest folders above it, oldest, shortest."""
    return len(_COPY.findall(path.replace("_", " "))), len(Path(path).parts), int(born // 60), len(path), path


def find(base, folders: list, videos: bool = False, stop=lambda: False, tell=lambda t, part=None: None) -> dict:
    """{groups, folders, only, files, bytes, extra, missed}: see report()."""
    missed, by_size, count, total, all_ = [], {}, 0, 0, []
    for path, st in walk.files(folders, walk.VIDEO if videos else None, (shelf.home.kept(base) / "trash", shelf.home.kept(base) / "undo"), stop, missed):
        count, total = count + 1, total + st.st_size
        all_.append((path, st.st_size))
        by_size.setdefault(st.st_size, []).append({"path": path, "size": st.st_size, "mtime": st.st_mtime_ns, "born": getattr(st, "st_birthtime", 0) or st.st_mtime, "ino": (st.st_dev, st.st_ino)})
        if count % 500 == 0:
            tell(f"Looking through the folders: {count:,} files")
    if stop():
        raise ffmpeg.Stopped("Stopped.")
    empty = len(by_size.pop(0, []))
    maybe = [f for rows in by_size.values() if len(rows) > 1 for f in rows]

    def step(field: str, rows: list, words: str, work) -> list[list]:
        """Fills in one fingerprint and gives back the groups that are still the same."""
        fresh, last, need, read = [], time.monotonic(), sum(r["size"] for r in rows), [0]
        def keep():
            with shelf.door(base) as c:
                for r in fresh:
                    shelf.note(c, r["path"], r["size"], r["mtime"], r.get("part", ""), r.get("full", ""))
            fresh.clear()
        try:
            for n, r in enumerate(rows):
                if stop():
                    raise ffmpeg.Stopped("Stopped.")
                if not r.get(field):
                    def grown(k, r=r):
                        read[0] += k
                        tell(f"{words}: {n + 1:,} of {len(rows):,} files, {read[0] / 1e9:.1f} of {need / 1e9:.1f} GB", read[0] / max(1, need))
                    before = read[0]
                    try:
                        r[field] = work(r, grown)
                        fresh.append(r)
                    except ffmpeg.Stopped:
                        raise
                    except OSError as exc:
                        missed.append(f"{r['path']}: {exc.strerror or exc}")
                    read[0] = before
                read[0] += r["size"]
                if field == "part" and n % 50 == 0:
                    tell(f"{words}: {n + 1:,} of {len(rows):,} files", (n + 1) / len(rows))
                if len(fresh) >= 200 or time.monotonic() - last > 15:
                    keep()
                    last = time.monotonic()
        finally:
            keep()                                    # what was read is not read again after Stop
        same: dict = {}
        for r in rows:
            if r.get(field):
                same.setdefault((r["size"], r[field]), []).append(r)
        return [g for g in same.values() if len(g) > 1]

    with shelf.door(base) as c:
        for r in maybe:
            r.update({k: v for k, v in shelf.known(c, r["path"], r["size"], r["mtime"]).items() if k in ("part", "full")})
    likely = step("part", maybe, "Comparing the likely ones", lambda r, grown: mark(r["path"], r["size"]))
    sure = step("full", [r for g in likely for r in g], "Reading them completely", lambda r, grown: whole(r["path"], stop, grown))
    groups = []
    for g in sure:
        g.sort(key=lambda r: rank(r["path"], r["born"]))
        names = {r["ino"] for r in g if r["ino"][1]}
        groups.append({"size": g[0]["size"], "full": g[0]["full"], "keep": g[0]["path"], "copies": [r["path"] for r in g[1:]], "linked": len(names) == 1 and len(g) > 1})
    groups.sort(key=lambda g: -g["size"] * len(g["copies"]))
    folders_, only = ([], []) if videos else twins.find(folders, all_, groups, missed, rank)      # only videos were looked at: about the other files in a folder nothing is known
    return {"groups": groups, "folders": folders_, "only": only, "files": count, "bytes": total, "empty": empty, "missed": missed, "videos": videos, "looked": [str(f) for f in folders], "at": time.time(),
            "extra": sum(g["size"] * len(g["copies"]) for g in groups if not g["linked"])}


def gb(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} KB"


def count(n: int) -> str:
    return f"{n:,} file{'' if n == 1 else 's'}"


def report(found: dict, out: Path) -> tuple[Path, Path]:
    """copies.csv for Excel, copies.json for the model and the page."""
    out.mkdir(parents=True, exist_ok=True)
    table, data = out / "copies.csv", out / "copies.json"
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["What", "Group", "Looks like the original", "Copy", "MB", "Note"])
        for n, t in enumerate(found["folders"], 1):
            w.writerows(["folder", f"F{n}", t["keep"], c, round(t["size"] / 1e6, 1), f"{count(t['files'])}, all the same"] for c in t["copies"])
        for o in found["only"]:
            w.writerow(["folder", "", "", o["folder"], round(o["size"] / 1e6, 1), f"{count(o['files'])}, all of them also somewhere else"])
        for n, g in enumerate(found["groups"], 1):
            w.writerows(["file", n, g["keep"], c, round(g["size"] / 1e6, 1), "one file under two names (a link), takes no space" if g["linked"] else ""] for c in g["copies"])
        for g in found.get("alike") or []:
            w.writerows(["looks the same (a guess)", "", g["keep"], c["path"], round(c["size"] / 1e6, 1), c["why"]] for c in g["copies"])
    data.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    return table, data


def text(found: dict, most: int = 8) -> str:
    n = sum(len(g["copies"]) for g in found["groups"])
    out = [f"{found['files']:,} {'videos' if found['videos'] else 'files'} looked at, {gb(found['bytes'])}. {n:,} of them {'is an extra copy' if n == 1 else 'are extra copies'} of another, {gb(found['extra'])}." if n else f"{found['files']:,} {'videos' if found['videos'] else 'files'} looked at, {gb(found['bytes'])}. No two are identical."]
    if found["folders"]:
        out.append(f"Whole folders that are copies ({len(found['folders'])}):")
        out += [f"- {c} = {t['keep']} ({count(t['files'])}, {gb(t['size'])})" for t in found["folders"][:most] for c in t["copies"][:4]]
    if found["only"]:
        out.append(f"Folders in which every file is also somewhere else ({len(found['only'])}):")
        out += [f"- {o['folder']} ({count(o['files'])}, {gb(o['size'])})" for o in found["only"][:most]]
    if found["groups"]:
        out.append("Biggest groups of identical files (first the one that looks like the original):")
        out += [f"- {g['keep']} ({gb(g['size'])}{', only a link, takes no space' if g['linked'] else ''}) = {'; '.join(g['copies'][:4])}{' and ' + str(len(g['copies']) - 4) + ' more' if len(g['copies']) > 4 else ''}" for g in found["groups"][:most]]
    if found.get("alike"):
        out.append(f"Look the same but are other files, A GUESS, look at them before anything is deleted ({len(found['alike'])}):")
        out += [f"- {g['keep']} ~ {'; '.join(c['path'] + ' (' + c['why'] + ')' for c in g['copies'][:3])}" for g in found["alike"][:most]]
    if found["missed"]:
        out.append(f"{len(found['missed'])} could not be read or were left out, such as: {found['missed'][0]}")
    return "\n".join(out)


def load(file: Path) -> dict:
    try:
        return json.loads(Path(file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("There is no list of copies any more. Look for copies again.") from None
