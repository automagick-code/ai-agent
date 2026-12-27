"""FROM THE EDIT LIST TO A CLIP (H.264, ready for YouTube). Every piece is first made alike (size, pictures a second, sound), then they are joined. All lengths are counted in whole pictures, so sound and picture never drift apart."""
from __future__ import annotations

import math
import shutil
import tempfile
from pathlib import Path

from . import copies, edits, ffmpeg, looks, pieces, shelf, words

CARD = 3                                              # seconds a title card stands


def measure(base, edit: dict, stop=lambda: False) -> dict:
    """{source: {id, facts}}; a piece without an end goes to the end of its video."""
    got = {}
    for n, p in enumerate(edit["pieces"], 1):
        if p["source"]:
            if p["source"] not in got:
                id_, f = looks.measured(base, p["source"], stop)
                got[p["source"]] = {"id": id_, **f}
            length = got[p["source"]]["length"]
            p["to"] = min(p["to"] or length, length)
            if p["from"] >= p["to"]:
                raise ValueError(f"piece {n}: {Path(p['source']).name} is only {ffmpeg.clock(length)} long, so there is nothing at {ffmpeg.clock(p['from'])}.")
    return got


def timeline(edit: dict, got: dict) -> dict:
    """{wide, high, fps, frames, parts: [{card | source, from, frames, at, move, over}]}. over: so many pictures lie on top of the part before; at: where it begins in the clip."""
    first = next(iter(got.values()), {"width": 1920, "height": 1080, "fps": 30})
    fps = edit["fps"] or min(edits.RATES, key=lambda r: abs(r - (first["fps"] or 30)))
    small = edits.SIZES[edit["size"]]
    if small:
        wide, high = math.ceil(small * 16 / 9 / 2) * 2, small
        if first["height"] > first["width"]:          # filmed upright: the clip is upright too
            wide, high = high, wide
    else:
        wide, high = max(2, first["width"] // 2 * 2), max(2, first["height"] // 2 * 2)
    parts = []
    for p in edit["pieces"]:
        frames = max(1, round((p["to"] - p["from"]) * fps)) if p["source"] else 0
        over = round(p["seconds"] * fps)
        if p["title"]:
            parts.append({"card": p["title"], "frames": CARD * fps, "move": p["transition"], "over": over})
        if p["source"]:
            parts.append({"source": p["source"], "from": p["from"], "frames": frames, "move": "crossfade" if p["title"] and p["transition"] != "cut" else "cut" if p["title"] else p["transition"], "over": over, "title": p["title"]})
    at = 0
    for n, p in enumerate(parts):
        before = parts[n - 1]["frames"] if n else p["frames"]
        p["over"] = 0 if p["move"] == "cut" else min(p["over"], int(before * .45), int(p["frames"] * .45))
        if p["over"] < 2:
            p["move"], p["over"] = "cut", 0
        p["at"] = max(0, at - (p["over"] if n else 0))
        at = p["at"] + p["frames"]
    return {"wide": wide, "high": high, "fps": fps, "frames": at, "parts": parts}


def subtitles(base, line: dict, got: dict) -> list:
    """What is said, moved to where it is said in the clip."""
    rows, fps = [], line["fps"]
    for p in line["parts"]:
        if p.get("source"):
            begin, end = p["at"] / fps, (p["at"] + p["frames"]) / fps
            for a, b, t in (shelf.video(base, got[p["source"]]["id"]).get("words") or {}).get("rows") or []:
                a, b = begin + a - p["from"], begin + b - p["from"]
                if min(b, end) - max(a, begin) > .2:
                    rows.append([max(a, begin), min(b, end), t])
    rows.sort()
    for x, y in zip(rows, rows[1:]):
        x[1] = min(x[1], y[0]) if y[0] > x[0] else x[1]
    return rows


def join(line: dict, runs: list, burn: bool) -> list:
    """The arguments that lay the runs over each other. runs: [(file, frames, move, over)]"""
    fps, args, graph = line["fps"], [x for r in runs for x in ("-i", r[0])], []
    for n in range(len(runs)):
        graph.append(f"[{n}:v]settb=AVTB,fps={fps},format=yuv420p[p{n}]")
    v, a, total = "p0", "0:a", runs[0][1]
    for n, (_file, frames, move, over) in enumerate(runs[1:], 1):
        graph += [f"[{v}][p{n}]xfade=transition={'fadeblack' if move == 'fade' else 'fade'}:duration={over / fps:.6f}:offset={(total - over) / fps:.6f}[v{n}]", f"[{a}][{n}:a]acrossfade=d={over / fps:.6f}:c1=tri:c2=tri[a{n}]"]
        v, a, total = f"v{n}", f"a{n}", total + frames - over
    if burn:
        graph.append(f"[{v}]subtitles=words.srt:force_style='Fontname=Segoe UI,Fontsize=16,Outline=1,Shadow=0,MarginV=22'[out]")
        v = "out"
    return [*args, "-filter_complex", ";".join(graph), "-map", f"[{v}]", "-map", f"[{a}]" if a != "0:a" else a, *pieces.ENCODE, "-r", str(fps)]


def render(base, edit: dict, folder: Path, job, target: Path | None = None) -> dict:
    """{file, srt, seconds}. Written beside first and moved when it is whole."""
    got = measure(base, edit, job.stopped)
    line = timeline(edit, got)
    parts, fps, subs = line["parts"], line["fps"], subtitles(base, line, got) if edit["subtitles"] != "none" else []
    if sum(p["over"] > 0 for p in parts) > 60:
        raise ValueError("More than 60 transitions in one clip is too much at once. Make two clips, or set most transitions to cut.")
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < 1e9 + line["frames"] / fps * line["wide"] * line["high"] * 1.6:
        raise ValueError("Not enough room on the disk for this clip.")
    out = target or edits.free(folder / (edits.plain_name(edit["name"]) + ".mp4"))
    runs, gains = [], {}
    if edit["level"]:
        for source, f in got.items():
            if f["sound"]:
                job.tell(f"How loud is {Path(source).name}")
                used = [p for p in edit["pieces"] if p["source"] == source]
                gains[source] = pieces.gain(base, source, min(p["from"] for p in used), max(p["to"] for p in used), job.stopped)
    single = not any(p["over"] for p in parts[1:]) and edit["subtitles"] != "burn"      # only cuts: made once, joined as it is
    with tempfile.TemporaryDirectory(dir=folder, prefix=".making-", ignore_cleanup_errors=True) as d:
        work = Path(d)
        for n, p in enumerate(parts):
            job.tell(f"Making piece {n + 1} of {len(parts)}", n / len(parts) * .7)
            pieces.part(base, p, line, got, gains, work, f"p{n}", single, min(fps // 2, p["frames"] // 2) if n == len(parts) - 1 and edit["end"] == "fade" else 0, not n, job.stopped)
            if n and p["move"] == "cut":
                runs[-1][0].append(n)
                runs[-1][1] += p["frames"]
            else:
                runs.append([[n], p["frames"], p["move"], p["over"]])
        for r in runs:
            if len(r[0]) > 1:
                (work / f"r{r[0][0]}.txt").write_text("".join(f"file 'p{n}.mov'\n" for n in r[0]), encoding="utf-8")
                ffmpeg.run(base, ["-f", "concat", "-safe", "0", "-i", f"r{r[0][0]}.txt", "-c", "copy", f"r{r[0][0]}.mov"], job.stopped, cwd=d)
        rows = [(f"{'r' if len(r[0]) > 1 else 'p'}{r[0][0]}.mov", *r[1:]) for r in runs]
        if subs:
            (work / "words.srt").write_text(words.srt(subs), encoding="utf-8")
        inside = ["-i", "words.srt"] if subs and edit["subtitles"] == "inside" else []
        job.tell("Joining the pieces", .7)
        args = ["-i", rows[0][0], *inside, "-map", "0:v", "-map", "0:a", "-c:v", "copy"] if single else join(line, rows, bool(subs) and edit["subtitles"] == "burn")
        if inside and not single:
            at = args.index("-filter_complex")
            args = [*args[:at], *inside, *args[at:]]
        more = ["-map", f"{1 if single else len(rows)}:s", "-c:s", "mov_text"] if inside else []
        ffmpeg.run(base, [*args, *more, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{line['frames'] / fps:.6f}", "done.mp4"], job.stopped, lambda x: job.tell("Joining the pieces", .7 + .3 * x), line["frames"] / fps, cwd=d)
        shutil.move(str(work / "done.mp4"), str(out))
        srt = ""
        if subs and edit["subtitles"] == "file":
            srt = str(out.with_suffix(".srt"))
            shutil.copyfile(work / "words.srt", srt)
    job.files += [str(out), *([srt] if srt else [])]
    no_words = edit["subtitles"] != "none" and not subs
    return {"file": str(out), "srt": srt, "seconds": line["frames"] / fps, "said": f"Made {out}: {ffmpeg.clock(line['frames'] / fps)}, {line['wide']}x{line['high']}, {fps} pictures a second, {copies.gb(out.stat().st_size)}."
            + (f" Subtitles: {srt}." if srt else "") + (" No subtitles, for what is said in these videos is not written down yet: op overview first." if no_words else "")}


def cut(base, path: Path, start: float, end: float, folder: Path, job, fast: bool = False, title: str = "") -> dict:
    """One piece out of one video. fast: nothing is made anew, it begins at the nearest key frame before, up to some seconds early."""
    if not fast:
        edit = edits.check({"name": title or f"{path.stem} {ffmpeg.clock(start).replace(':', '.')}", "size": "source", "level": False, "pieces": [{"source": str(path), "from": start, "to": end}]}, path.parent)
        return render(base, edit, folder, job)
    _id, f = looks.measured(base, path, job.stopped)
    end = min(end or f["length"], f["length"])
    if start >= end:
        raise ValueError(f"{path.name} is only {ffmpeg.clock(f['length'])} long.")
    folder.mkdir(parents=True, exist_ok=True)
    out = edits.free(folder / f"{edits.plain_name(title or f'{path.stem} ' + ffmpeg.clock(start).replace(':', '.'))}{path.suffix}")
    try:
        ffmpeg.run(base, ["-ss", f"{start:.3f}", "-i", str(path), "-t", f"{end - start:.3f}", "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-avoid_negative_ts", "make_zero", str(out)], job.stopped, job.tell and (lambda x: job.tell("Copying", x)), end - start)
    except ValueError:
        out.unlink(missing_ok=True)
        raise
    job.files.append(str(out))
    return {"file": str(out), "srt": "", "seconds": end - start, "said": f"Made {out}, copied as it is. It may begin up to some seconds early (at a key frame); without fast it is exact."}
