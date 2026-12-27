"""ONE PIECE OF A CLIP, or one title card: the same size, pictures a second and loudness for all, and exactly so many pictures long (render.py joins them)."""
from __future__ import annotations

import re
from pathlib import Path

from . import ffmpeg

LOUD = -14                                            # LUFS, what YouTube plays at
BACK = "0x14171b"


def ass(text: str, wide: int, high: int) -> str:
    """A title card as a subtitle file: letters, line ends and sizes are taken care of by the player's own library."""
    clean, size = text.replace("\\", "/").replace("{", "(").replace("}", ")"), round(min(wide, high) * (.085 if len(text) < 60 else .06))
    return (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {wide}\nPlayResY: {high}\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            f"Style: T,Segoe UI,{size},&H00FFFFFF,&H00000000,&H00000000,1,0,0,5,{wide // 10},{wide // 10},0\n\n[Events]\nFormat: Layer, Start, End, Style, Text\nDialogue: 0,0:00:00.00,9:00:00.00,T,{clean}\n")


def gain(base, source: str, start: float, end: float, stop) -> float:
    """So many dB louder or softer until it is as loud as YouTube wants it. One number for all of a source, so nothing pumps."""
    said = ffmpeg.run(base, ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", source, "-vn", "-sn", "-af", f"loudnorm=I={LOUD}:TP=-1:print_format=json", "-f", "null", "-"], stop, level="info")[1]
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', said)
    loud = float(m[1]) if m else -99.0
    return 0.0 if loud < -60 else round(max(-20.0, min(20.0, LOUD - loud)), 2)


ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]


def part(base, p: dict, line: dict, got: dict, gains: dict, work: Path, name: str, final: bool, last_fade: int, first: bool, stop) -> None:
    """One piece or one card, exactly so many pictures long."""
    w, h, fps, n = line["wide"], line["high"], line["fps"], p["frames"]
    samples, black = n * 48000 // fps, []
    sound = [f"atrim=end_sample={samples}", "asetpts=N/SR/TB"]
    if first and p["over"]:                           # the clip begins out of black
        black, sound = [f"fade=t=in:s=0:n={p['over']}"], [*sound, f"afade=t=in:d={p['over'] / fps:.4f}"]
    if last_fade:
        black, sound = [*black, f"fade=t=out:s={n - last_fade}:n={last_fade}"], [*sound, f"afade=t=out:st={(n - last_fade) / fps:.4f}:d={last_fade / fps:.4f}"]
    if p.get("card"):
        (work / f"{name}.ass").write_text(ass(p["card"], w, h), encoding="utf-8")
        inputs = ["-f", "lavfi", "-i", f"color=c={BACK}:s={w}x{h}:r={fps}", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        picture, a, heard = [f"ass={name}.ass"], "[1:a]", []
    else:
        f, long = got[p["source"]], n / fps + 1
        inputs = ["-ss", f"{p['from']:.3f}", "-t", f"{long:.3f}", "-i", p["source"]]
        picture = [f"fps={fps}:start_time=0", f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos", f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"]
        a, heard = "[0:a:0]", ["aresample=48000:async=1:first_pts=0", "aformat=channel_layouts=stereo", *([f"volume={g}dB", "alimiter=limit=0.89:level=disabled"] if (g := gains.get(p["source"], 0)) else []), "apad"]
        if not f["sound"]:
            inputs, a, heard = [*inputs, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"], "[1:a]", []
    graph = f"[0:v:0]{','.join([*picture, 'setsar=1', 'format=yuv420p', 'tpad=stop=-1:stop_mode=clone', f'trim=end_frame={n}', 'setpts=PTS-STARTPTS', *black])}[v];{a}{','.join([*heard, *sound])}[a]"
    ffmpeg.run(base, [*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-r", str(fps), *(ENCODE if final else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14"]), "-bf", "0", "-c:a", "pcm_s16le", "-video_track_timescale", str(fps * 512), "-map_metadata", "-1", f"{name}.mov"], stop, cwd=str(work))
