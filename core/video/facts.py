"""WHAT CAN BE MEASURED in a video (ffprobe), where the picture changes, and single pictures out of it."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import ffmpeg


def _number(text, usual=0.0) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return usual


def _rate(text) -> float:
    a, _, b = str(text or "0").partition("/")
    return round(_number(a) / (_number(b or 1) or 1), 3)


def probe(base, path) -> dict:
    """{length, size, width, height, fps, video, sound, channels, date, bitrate, timecode}. Raises when it is no video."""
    path = Path(path)
    try:
        got = json.loads(ffmpeg.go([ffmpeg.need(base, "ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], seconds=120)[0])
    except ValueError as exc:
        if str(exc) == ffmpeg.MISSING:
            raise
        raise ValueError(f"{path.name} can not be read as a video: {str(exc)[-200:]}") from None
    streams, fmt = got.get("streams") or [], got.get("format") or {}
    v = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v:
        raise ValueError(f"{path.name} has no picture in it" + (", only sound." if a else "."))
    wide, high = int(v.get("width") or 0), int(v.get("height") or 0)
    turn = next((_number(d.get("rotation")) for d in v.get("side_data_list") or [] if "rotation" in d), 0)
    if abs(turn) % 180 == 90:                         # filmed upright with a phone
        wide, high = high, wide
    tags = {k.lower(): x for s in (v, fmt) for k, x in (s.get("tags") or {}).items()}
    code = next((x["tags"]["timecode"] for x in streams if (x.get("tags") or {}).get("timecode")), "")
    st = path.stat()
    return {"length": round(_number(fmt.get("duration")) or _number(v.get("duration")), 3), "size": st.st_size, "width": wide, "height": high, "fps": _rate(v.get("avg_frame_rate")) or _rate(v.get("r_frame_rate")),
            "video": v.get("codec_name", ""), "sound": (a or {}).get("codec_name", ""), "channels": int((a or {}).get("channels") or 0), "bitrate": int(_number(fmt.get("bit_rate"))), "timecode": code,
            "date": str(tags.get("creation_time") or "")[:16].replace("T", " ") or datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")}


def changes(base, path, length: float, stop=lambda: False, tell=None) -> list[float]:
    """The times at which the picture becomes another one. Only key frames are looked at: an hour takes seconds, not minutes."""
    said = ffmpeg.run(base, ["-skip_frame", "nokey", "-i", str(path), "-an", "-sn", "-vf", "scale=320:-2,select='gt(scene,0.25)',showinfo", "-fps_mode", "passthrough", "-f", "null", "-"], stop, tell, length, level="info")[1]
    return [float(m) for m in re.findall(r"Parsed_showinfo.*?pts_time:\s*([\d.]+)", said)]


def spread(times: list[float], length: float, most: int) -> list[float]:
    """At most so many moments, over the whole video: one in each part of it, at a change of the picture where there is one (a second later, when it stands)."""
    if length <= 0:
        return [0.0]
    most = max(1, min(most, int(length // 4) + 1))
    part, out = length / most, []
    for n in range(most):
        inside = [t + 1 for t in times if n * part <= t + 1 < (n + 1) * part]
        out.append(round(min(inside[0] if inside else (n + .5) * part, max(0, length - .5)), 2))
    return out


def picture(base, path, at: float, wide: int = 1024, stop=lambda: False) -> bytes:
    """One picture as JPEG."""
    got = ffmpeg.run(base, ["-ss", f"{at:.3f}", "-i", str(path), "-an", "-sn", "-frames:v", "1", "-vf", f"scale='min({wide},iw)':-2", "-q:v", "4", "-f", "image2pipe", "-c:v", "mjpeg", "-"], stop, raw=True)[0]
    if not got:
        raise ValueError(f"there is no picture at {ffmpeg.clock(at)}")
    return got
