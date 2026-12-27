"""ONE VIDEO, OR ALL IN A FOLDER: measured, listened to, looked at, summed up. Each part is kept when it is done, so it can stop at any time and goes on where it was. What is missing (no listening model, no model that sees) is said, and made up for the next time."""
from __future__ import annotations

import math
from pathlib import Path

from . import about, copies, ffmpeg, looks, shelf, walk, words


def missing(have: dict, can: dict, pictures: int) -> list[str]:
    """What is still to be done with what is here now."""
    out, f = [], have.get("facts") or {}
    if f.get("sound") and can["hear"] and not (have.get("words") or {}).get("done"):
        out.append("words")
    if pictures and can["see"] and not (have.get("pictures") or {}).get("done"):
        out.append("pictures")
    if can["model"] and (out or not have.get("about")) and (have.get("words") or have.get("pictures") or out):
        out.append("about")
    return out


def able(base, port: int) -> dict:
    return {"hear": bool(words.ready(base)), "see": about.can_see(port), "model": bool(port)}


def count(length: float, every: int) -> int:
    """So many pictures: one for each stretch of so many seconds, never fewer than eight. every 0 = none."""
    return max(8, math.ceil(length / every)) if every > 0 else 0


def one(base, path, job, pictures: int | None = None, voice_model: str = "", again: bool = False, looker=about.see, asker=None, can=able, every: int = 60) -> dict:
    """Everything that can be done now. The answer is what is known; "left" says what could not be done and why."""
    path, left = Path(path), []
    id_, f = looks.measured(base, path, job.stopped)
    pictures = count(f["length"], every) if pictures is None else pictures
    if again:
        shelf.put(base, id_, path.name, words=None, pictures=None, about=None)
    have, able_ = shelf.video(base, id_), can(base, job.port())
    todo = missing(have, able_, pictures)
    if f["sound"] and not able_["hear"] and not have.get("words"):
        left.append(words.MISSING)
    if pictures and not able_["see"] and not have.get("pictures"):
        left.append("The pictures were not looked at: the loaded model can not see. Load one with pictures (an mmproj file) and do it again.")
    say = lambda t, part=None: job.tell(f"{path.name}: {t}", part)      # noqa: E731
    if "words" in todo:
        job.turn(model=False)
        try:
            words.hear(base, path, f["length"], have.get("words"), lambda w: shelf.put(base, id_, path.name, words=w), voice_model, job.stopped, say)
        except ffmpeg.Stopped:
            raise
        except ValueError as exc:
            left.append(f"Listening went wrong: {exc}")
    if "pictures" in todo:
        try:
            about.pictures(base, path, f, job.port, pictures, have.get("pictures"), lambda p: shelf.put(base, id_, path.name, pictures=p), job.turn, job.stopped, say, looker)
        except ffmpeg.Stopped:
            raise
        except (ValueError, OSError, KeyError) as exc:
            left.append(f"Looking at the pictures went wrong: {exc}")
    have = shelf.video(base, id_)
    if "about" in todo:
        try:
            shelf.put(base, id_, path.name, about=about.write(path.name, f, have.get("words"), have.get("pictures"), job.port, job.turn, say, asker))
        except ffmpeg.Stopped:
            raise
        except (ValueError, OSError, KeyError) as exc:
            left.append(f"No summary: {exc}")
    elif not have.get("about") and not able_["model"]:
        left.append("No summary yet: no model is loaded.")
    return {**shelf.video(base, id_), "path": str(path), "left": left}


def folder(base, folders: list, job, **how) -> str:
    """One after the other. A copy of one that is done is not done again."""
    paths = [p for p, _st in walk.files(folders, walk.VIDEO, stop=job.stopped)]
    seen, bad, left = set(), [], {}
    for n, path in enumerate(paths):
        job.inside(n, len(paths))
        job.tell(Path(path).name)
        job.turn(model=False)
        try:
            id_ = copies.identity(base, path)
            if id_ in seen:
                continue
            for why in one(base, path, job, **how)["left"]:
                left[why] = left.get(why, 0) + 1
            seen.add(id_)
        except ffmpeg.Stopped:
            raise
        except (ValueError, OSError) as exc:
            if str(exc) == ffmpeg.MISSING:
                raise
            bad.append(f"{path}: {exc}")
    job.inside()
    twice = len(paths) - len(seen) - len(bad)
    return f"{len(paths):,} videos{f', {twice:,} of them copies of others' if twice else ''}. They stand in the list now (op find)." + "".join(f"\nIn {k} of them: {w}" for w, k in left.items()) \
        + (f"\n{len(bad)} could not be read: " + "; ".join(bad[:5]) if bad else "")


def text(got: dict, long: bool = True) -> str:
    """For the model and for reading."""
    f, a = got.get("facts") or {}, got.get("about") or {}
    out = [f"{got.get('path') or got.get('name')}", f"{ffmpeg.clock(f.get('length', 0))}, {copies.gb(f.get('size', 0))}, {f.get('width')}x{f.get('height')} at {f.get('fps')} pictures a second, {f.get('video')}, sound: {f.get('sound') or 'none'}, from {f.get('date')}"]
    if a:
        out += [f"Title: {a['title']}  ({a['kind']}; {', '.join(a['tags'])})", f"Summary: {a['summary']}"]
        out += ["Topics:", *(f"- {ffmpeg.clock(t['at'])} to {ffmpeg.clock(t['to'])} {t['title']}: {t['about']}" for t in a["topics"])] if a["topics"] else []
    if long and (got.get("pictures") or {}).get("rows"):
        out += ["Seen:", *(f"- {ffmpeg.clock(p['at'])} {p['seen']}{' Reads: ' + p['words'] if p['words'] else ''}" for p in got["pictures"]["rows"])]
    w = got.get("words")
    if w:
        out.append(f"What is said is written down ({len(w['rows'])} sentences{', ' + w['language'] if w['language'] else ''}): op text shows it." if w["rows"] else "Nothing is said in it.")
    out += [f"NOT DONE: {x}" for x in got.get("left") or []]
    return "\n".join(out)
