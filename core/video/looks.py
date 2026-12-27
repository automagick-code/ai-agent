"""LOOKS THE SAME, IS ANOTHER FILE: a video that was saved again (smaller, another format). Same length, and eight small gray pictures of the same moments that are alike. Always only a guess, and said so."""
from __future__ import annotations

from pathlib import Path

from . import copies, facts, ffmpeg, shelf, walk

AT = (.06, .18, .31, .43, .56, .68, .81, .93)
NEAR = 7                                              # of 64 points, on average


def prints(base, path, length: float, stop=lambda: False) -> list[str]:
    """One fingerprint per moment: is each point brighter than the one right of it? "" = a picture without anything on it (black, white)."""
    out = []
    for part in AT:
        try:
            raw = ffmpeg.run(base, ["-ss", f"{length * part:.3f}", "-i", str(path), "-an", "-sn", "-frames:v", "1", "-vf", "scale=9:8:flags=area,format=gray", "-f", "rawvideo", "-"], stop, raw=True)[0]
        except ffmpeg.Stopped:
            raise
        except ValueError:
            raw = b""
        if len(raw) < 72 or max(raw[:72]) - min(raw[:72]) < 12:
            out.append("")
            continue
        out.append(f"{sum((raw[y * 9 + x] > raw[y * 9 + x + 1]) << (y * 8 + x) for y in range(8) for x in range(8)):016x}")
    return out


def far(a: list[str], b: list[str]) -> float | None:
    """0 = the same picture, 32 = nothing in common. None = too little to go by."""
    both = [(int(x, 16) ^ int(y, 16)).bit_count() for x, y in zip(a, b) if x and y]
    return sum(both) / len(both) + (0 if max(both) < 20 else 10) if len(both) >= 4 else None


def measured(base, path, stop=lambda: False) -> tuple[str, dict]:
    """(its identity, its facts), from the shelf or fresh."""
    id_ = copies.identity(base, path)
    have = shelf.video(base, id_)
    if not have.get("facts"):
        have["facts"] = facts.probe(base, path)
        shelf.put(base, id_, Path(path).name, facts=have["facts"])
    return id_, have["facts"]


def find(base, folders: list, stop=lambda: False, tell=lambda t, part=None: None, near: int = NEAR) -> list[dict]:
    """[{keep, copies: [{path, size, why}]}]: one file of each content; the best picture is the one to keep."""
    rows, seen = [], set()
    paths = [p for p, _st in walk.files(folders, walk.VIDEO, stop=stop)]
    for n, path in enumerate(paths):
        if stop():
            raise ffmpeg.Stopped("Stopped.")
        tell(f"How long is each video: {n + 1:,} of {len(paths):,}", (n + 1) / len(paths))
        try:
            id_, f = measured(base, path, stop)
        except ffmpeg.Stopped:
            raise
        except (ValueError, OSError):
            continue
        if id_ not in seen and f["length"] >= 3:
            seen.add(id_)
            rows.append({"id": id_, "path": path, **f})
    rows.sort(key=lambda r: r["length"])
    close = lambda a, b: abs(a["length"] - b["length"]) <= max(1.0, a["length"] * .003)      # noqa: E731
    need = [r for n, r in enumerate(rows) if (n and close(rows[n - 1], r)) or (n + 1 < len(rows) and close(r, rows[n + 1]))]
    for n, r in enumerate(need):
        tell(f"Comparing pictures of videos of the same length: {n + 1:,} of {len(need):,}", (n + 1) / len(need))
        r["prints"] = shelf.video(base, r["id"]).get("prints")
        if r["prints"] is None:
            r["prints"] = prints(base, r["path"], r["length"], stop)
            shelf.put(base, r["id"], Path(r["path"]).name, prints=r["prints"])
    out, used = [], set()
    for r in sorted(need, key=lambda r: (-r["width"] * r["height"], -r["bitrate"], copies.rank(r["path"]))):
        if r["id"] in used:
            continue
        like = []
        for o in need:
            if o["id"] != r["id"] and o["id"] not in used and close(r, o) and (d := far(r["prints"], o["prints"])) is not None and d <= near:
                used.add(o["id"])
                like.append({"path": o["path"], "size": o["size"], "why": f"same length {ffmpeg.clock(o['length'])}, pictures {round(100 - d / .64)}% alike, {o['width']}x{o['height']} {o['video']} against {r['width']}x{r['height']} {r['video']}"})
        if like:
            used.add(r["id"])
            out.append({"keep": r["path"], "size": r["size"], "copies": like})
    return out
