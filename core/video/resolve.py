"""FOR FINISHING BY HAND: the edit list as a timeline that DaVinci Resolve (also the free one) imports: File, Import, Timeline. FCPXML with all pieces, transitions and title cards (made as small clips), and an EDL as the simplest way that every program reads.
Resolve itself can not be steered from outside in the free version, so files are the way."""
from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import quoteattr

from . import edits, ffmpeg, pieces, render, words


def _s(x: Fraction) -> str:
    """Seconds as FCPXML writes them: 0s, 5s, 1001/30000s"""
    x = Fraction(x)
    return f"{x.numerator}s" if x.denominator == 1 else f"{x.numerator}/{x.denominator}s"


def rate(fps: float) -> Fraction:
    """29.97 -> 30000/1001"""
    whole = round(fps)
    return Fraction(whole * 1000, 1001) if whole and abs(fps - whole * 1000 / 1001) < .004 else Fraction(fps).limit_denominator(1000) if fps else Fraction(30)


def start_of(timecode: str, fps: Fraction) -> Fraction:
    """A camera's time code (01:02:03:04) as seconds: Resolve counts from there and not from 0."""
    m = re.fullmatch(r"(\d+):(\d+):(\d+)([:;.])(\d+)", timecode or "")
    if not m:
        return Fraction(0)
    h, mi, s, f, base = int(m[1]), int(m[2]), int(m[3]), int(m[5]), round(fps)
    n = (h * 3600 + mi * 60 + s) * base + f
    if m[4] == ";":                                   # drop frame: two numbers a minute are left out, not every tenth
        n -= base // 15 * (h * 60 + mi - (h * 60 + mi) // 10)
    return n / fps


def fcpxml(name: str, line: dict, got: dict) -> str:
    fps, ids, formats, assets = line["fps"], {}, [], []
    formats.append(f'<format id="r0" name="FFVideoFormatRateUndefined" frameDuration="1/{fps}s" width="{line["wide"]}" height="{line["high"]}"/>')
    for p in line["parts"]:
        if p["source"] in ids:
            continue
        f, n = got[p["source"]], len(ids) + 1
        own = rate(f["fps"])
        begin, length = start_of(f.get("timecode", ""), own), Fraction(int(f["length"] * own), 1) / own
        ids[p["source"]] = (f"a{n}", begin, own)
        formats.append(f'<format id="r{n}" name="FFVideoFormatRateUndefined" frameDuration="{_s(1 / own)}" width="{f["width"]}" height="{f["height"]}"/>')
        sound = ' hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"' if f["sound"] else ""
        assets.append(f'<asset id="a{n}" name={quoteattr(Path(p["source"]).name)} start="{_s(begin)}" duration="{_s(length)}" hasVideo="1" format="r{n}"{sound}>'
                      f'<media-rep kind="original-media" src={quoteattr(Path(p["source"]).absolute().as_uri())}/></asset>')
    rows, parts = [], line["parts"]
    for n, p in enumerate(parts):
        before, after = p["over"] if n else 0, parts[n + 1]["over"] if n + 1 < len(parts) else 0      # a transition lies half on each side of the cut; the clips give their hidden ends for it
        left, right = before // 2, after - after // 2
        id_, begin, own = ids[p["source"]]
        if before:
            rows.append(f'<transition name="Cross Dissolve" offset="{_s(Fraction(p["at"], fps))}" duration="{_s(Fraction(before, fps))}"/>')
        start = begin + Fraction(round((Fraction(p["from"]).limit_denominator(100000) + Fraction(left, fps)) * own), 1) / own
        rows.append(f'<asset-clip ref="{id_}" name={quoteattr(p.get("title") or Path(p["source"]).stem)} offset="{_s(Fraction(p["at"] + left, fps))}" start="{_s(start)}" duration="{_s(Fraction(p["frames"] - left - right, fps))}" tcFormat="NDF"/>')
    inside = "\n            ".join(rows)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.9">\n  <resources>\n    ' + "\n    ".join(formats + assets) + f'\n  </resources>\n  <library>\n    <event name={quoteattr(name)}>\n      <project name={quoteattr(name)}>\n'
            f'        <sequence format="r0" duration="{_s(Fraction(line["frames"], fps))}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">\n          <spine>\n            {inside}\n          </spine>\n        </sequence>\n      </project>\n    </event>\n  </library>\n</fcpxml>\n')


def _source(p: dict, f: dict, fps: int) -> int:
    """Where a piece begins in its video, as an EDL counts: the camera's time code as it is written, plus the time."""
    m = re.fullmatch(r"(\d+):(\d+):(\d+)[:;.](\d+)", f.get("timecode") or "")
    return round(((int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / max(1, round(f["fps"])) if m else 0) + p["from"]) * fps)


def _code(frames: int, fps: int) -> str:
    s = frames // fps
    return f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02}:{frames % fps:02}"


def edl(name: str, line: dict, got: dict) -> str:
    """CMX 3600, picture and sound in one line."""
    fps, parts = line["fps"], line["parts"]
    out = [f"TITLE: {re.sub(r'[^ -~]', '_', name)[:60]}", "FCM: NON-DROP FRAME", ""]
    for n, p in enumerate(parts):
        begin = _source(p, got[p["source"]], fps)
        hidden = parts[n + 1]["over"] if n + 1 < len(parts) else 0      # its end lies under the next one
        long, at, before = p["frames"] - hidden, p["at"], parts[n - 1] if n else None
        if before and p["over"]:
            last = _source(before, got[before["source"]], fps) + before["frames"] - p["over"]
            out += [f"{n + 1:03}  AX       B     C        {_code(last, fps)} {_code(last, fps)} {_code(at, fps)} {_code(at, fps)}", f"{n + 1:03}  AX       B     D    {p['over']:03} {_code(begin, fps)} {_code(begin + long, fps)} {_code(at, fps)} {_code(at + long, fps)}",
                    f"* FROM CLIP NAME: {Path(before['source']).name}", f"* TO CLIP NAME: {Path(p['source']).name}", ""]
        else:
            out += [f"{n + 1:03}  AX       B     C        {_code(begin, fps)} {_code(begin + long, fps)} {_code(at, fps)} {_code(at + long, fps)}", f"* FROM CLIP NAME: {Path(p['source']).name}", ""]
    return "\r\n".join(out)


def hand_over(base, edit: dict, folder: Path, job) -> str:
    """A folder for Resolve: NAME.fcpxml, NAME.edl, NAME.srt and the title cards. The videos stay where they are; the files only point at them."""
    got = render.measure(base, edit, job.stopped)
    line, name = render.timeline(edit, got), edits.plain_name(edit["name"])
    top, n = folder / f"{name} for Resolve", 2
    while top.exists():
        top, n = folder / f"{name} for Resolve ({n})", n + 1
    top.mkdir(parents=True)
    for k, p in enumerate(line["parts"]):
        if p.get("card"):
            job.tell("Making the title cards", k / len(line["parts"]))
            card = top / f"title {k + 1:02} {edits.plain_name(p['card'])[:40]}.mov"
            pieces.part(base, {**p, "over": 0}, line, got, {}, top, "card", True, 0, False, job.stopped)
            (top / "card.mov").replace(card)
            (top / "card.ass").unlink(missing_ok=True)
            got[str(card)] = {"id": "", "fps": line["fps"], "length": p["frames"] / line["fps"], "width": line["wide"], "height": line["high"], "sound": "pcm", "timecode": ""}
            line["parts"][k] = {**p, "source": str(card), "from": 0.0, "title": p["card"]}
    made = [top / f"{name}.fcpxml", top / f"{name}.edl"]
    made[0].write_text(fcpxml(edit["name"], line, got), encoding="utf-8")
    made[1].write_text(edl(edit["name"], line, got), encoding="ascii", errors="replace", newline="")
    rows = render.subtitles(base, {**line, "parts": [p for p in line["parts"] if got[p["source"]]["id"]]}, got)
    if rows:
        made.append(top / f"{name}.srt")
        made[2].write_text(words.srt(rows), encoding="utf-8")
    job.files += [str(m) for m in made]
    return (f"Ready for DaVinci Resolve in {top}: {ffmpeg.clock(line['frames'] / line['fps'])}, {len(line['parts'])} clips. In Resolve: File, Import, Timeline, then {name}.fcpxml. Does it not take it: {name}.edl (put the videos into the Media Pool first). "
            "Both kinds of transition come over as a cross dissolve; the loudness is set in Resolve." + (f" Subtitles: File, Import, Subtitle, {name}.srt." if rows else ""))
