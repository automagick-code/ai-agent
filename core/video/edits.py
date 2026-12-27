"""THE EDIT LIST: a small file (NAME.edit.json) that says which pieces of which videos make a clip. The model writes it, he can read and change it, render.py makes the clip and resolve.py hands it to DaVinci Resolve. The videos themselves are never changed.
{"name": "How to ...", "size": "1080p", "fps": 0, "level": true, "subtitles": "none", "end": "cut",
 "pieces": [{"source": "C:/Videos/a.mp4", "from": "1:02.5", "to": "2:10", "title": "Step 1", "transition": "crossfade", "seconds": 0.5}]}"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import ffmpeg

SIZES = {"source": 0, "720p": 720, "1080p": 1080, "1440p": 1440, "4k": 2160}
MOVES = ("cut", "crossfade", "fade")                  # fade: through black
SUBS = ("none", "file", "inside", "burn")
RATES = (24, 25, 30, 50, 60)                          # they fit evenly into 48000 samples of sound
USUAL = {"size": "1080p", "fps": 0, "level": True, "subtitles": "none", "end": "cut"}
ENDING, MOST = ".edit.json", 1500


def plain_name(text: str, usual: str = "clip") -> str:
    """A title as the name of a file, as Windows allows it."""
    name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(text)).split()).strip(". ")[:80].strip(". ")
    return f"_{name}" if re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", name, re.I) else name or usual


def free(path: Path) -> Path:
    """Nothing is written over: "clip.mp4" is there -> "clip (2).mp4"."""
    end = ENDING if path.name.endswith(ENDING) else path.suffix
    stem, n, out = path.name[:-len(end)] if end else path.name, 2, path
    while out.exists():
        out, n = path.with_name(f"{stem} ({n}){end}"), n + 1
    return out


def read(path: Path) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"The edit list {path} can not be read: {exc.strerror or exc}. op draft makes one from a video.") from None
    text = re.sub(r'("source"\s*:\s*")((?:[^"])*)"', lambda m: m[1] + re.sub(r"\\+", "/", m[2]) + '"', text)      # C:\Videos in a JSON file: a lone backslash is a fault there
    try:
        return check(json.loads(text), Path(path).parent)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is no proper JSON: {exc.msg} in line {exc.lineno}. Mend that line with edit_file.") from None


def check(data, folder: Path) -> dict:
    """The list with everything filled in, times as seconds. Every fault is said with the number of its piece."""
    if not isinstance(data, dict) or not isinstance(data.get("pieces"), list) or not data["pieces"]:
        raise ValueError('An edit list needs pieces: {"name": "...", "pieces": [{"source": "full path", "from": "0:10", "to": "0:42"}]}')
    if len(data["pieces"]) > MOST:
        raise ValueError(f"At most {MOST} pieces in one list.")
    out, faults = {**USUAL, **{k: data[k] for k in USUAL if data.get(k) is not None}, "name": str(data.get("name") or "clip"), "pieces": []}, []
    out["size"], out["subtitles"], out["end"] = str(out["size"]).lower(), str(out["subtitles"]).lower(), str(out["end"]).lower()
    for key, allowed in (("size", SIZES), ("subtitles", SUBS), ("end", ("cut", "fade"))):
        if out[key] not in allowed:
            faults.append(f"{key} is \"{out[key]}\", it can be: {', '.join(allowed)}")
    if out["fps"] not in (0, *RATES):
        faults.append(f"fps is {out['fps']}, it can be 0 (like the first video), {', '.join(map(str, RATES))}")
    for n, p in enumerate(data["pieces"], 1):
        if not isinstance(p, dict):
            faults.append(f"piece {n} is no {{...}}")
            continue
        one = {"title": " ".join(str(p.get("title") or "").split())[:200], "transition": str(p.get("transition") or "cut").lower(), "seconds": .5, "source": "", "from": 0.0, "to": 0.0}
        try:
            one["seconds"] = min(5.0, max(.1, float(p.get("seconds") or .5)))
        except (TypeError, ValueError):
            faults.append(f"piece {n}: seconds is \"{p.get('seconds')}\", it is a number like 0.5")
        if one["transition"] not in MOVES:
            faults.append(f"piece {n}: transition is \"{p.get('transition')}\", it can be: {', '.join(MOVES)}")
        if p.get("source"):
            source = Path(str(p["source"])).expanduser()
            source = source if source.is_absolute() else Path(folder) / source
            one["source"] = str(source)
            if not source.is_file():
                faults.append(f"piece {n}: there is no file {source}")
            try:
                one["from"], one["to"] = ffmpeg.seconds_of(p.get("from") or 0, "from"), ffmpeg.seconds_of(p["to"], "to") if p.get("to") not in (None, "") else 0.0
                if one["to"] and one["to"] <= one["from"]:
                    faults.append(f"piece {n}: to ({p['to']}) is not after from ({p.get('from')})")
            except ValueError as exc:
                faults.append(f"piece {n}: {exc}")
        elif not one["title"]:
            faults.append(f"piece {n} has neither a source nor a title")
        out["pieces"].append(one)
    if faults:
        raise ValueError("The edit list has faults: " + "; ".join(faults[:8]) + (f"; and {len(faults) - 8} more" if len(faults) > 8 else "") + ". Mend them with edit_file, then call this again.")
    return out


def write(data: dict, folder: Path) -> Path:
    """For him to read: one piece in one line."""
    folder.mkdir(parents=True, exist_ok=True)
    path = free(folder / (plain_name(data["name"]) + ENDING))
    show = lambda v: json.dumps(v, ensure_ascii=False)      # noqa: E731
    pieces = []
    for p in data["pieces"]:
        row = {"source": Path(p["source"]).as_posix(), "from": ffmpeg.clock(p["from"], True), "to": ffmpeg.clock(p["to"], True)} if p.get("source") else {}
        pieces.append(show({**row, **({"title": p["title"]} if p.get("title") else {}), **({"transition": p["transition"], "seconds": p.get("seconds", .5)} if p.get("transition", "cut") != "cut" else {})}))
    head = ",\n".join(f' "{k}": {show(data.get(k, USUAL.get(k)))}' for k in ("name", *USUAL))
    path.write_text("{\n" + head + ',\n "pieces": [\n  ' + ",\n  ".join(pieces) + "\n ]\n}\n", encoding="utf-8")
    return path


def silences(base, path, start: float, end: float, stop=lambda: False, tell=None, quiet: float = .8, loud: int = -35) -> list[tuple[float, float]]:
    """The parts in which something is heard, with a little air around them."""
    said = ffmpeg.run(base, ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(path), "-vn", "-sn", "-af", f"silencedetect=noise={loud}dB:d={quiet}", "-f", "null", "-"], stop, tell, end - start, level="info")[1]
    marks = [(m[1], start + max(0.0, float(m[2]))) for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", said)]
    out, at = [], start
    for what, t in marks:
        if what == "start":
            if t - at > .25:
                out.append((at, min(end, t + .15)))
            at = end
        else:
            at = max(start, t - .15)
    if end - at > .25:
        out.append((at, end))
    return [(round(a, 3), round(b, 3)) for a, b in out]


def draft(name: str, rows: list[dict], each: bool, moves: str = "crossfade") -> list[dict]:
    """A first edit list from the topics of videos: one clip with everything, or one clip per topic. rows: [{source, from, to, title, parts: [(from, to)]}]"""
    def pieces(r, first):
        parts = r.get("parts") or [(r["from"], r["to"])]
        return [{"source": r["source"], "from": a, "to": b, "title": r["title"] if not n and not each else "", "transition": moves if not n and not first else "cut", "seconds": .5} for n, (a, b) in enumerate(parts)]
    if each:
        return [{"name": f"{n:02} {r['title']}", "pieces": pieces(r, True)} for n, r in enumerate(rows, 1)]
    return [{"name": name, "pieces": [p for n, r in enumerate(rows) for p in pieces(r, not n)]}]
