"""SOMETHING IS WRONG (12-30 21:02, for people who do not know the app from inside): a text for a report on GitHub, which everybody can read. So nothing private goes in: no chats, no names of his files, no websites. He sees the whole text before he copies it; nothing is sent by the app."""
from __future__ import annotations

import os
import platform
import re
import subprocess
import time
from pathlib import Path

from . import hardware, selfcheck, which_copy

NEW = "https://github.com/automagick-code/ai-agent/issues/new"
MOST, TAIL = 8, 400_000
_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (ERROR|CRITICAL) (\S+): (.*)$")
_AT = re.compile(r'^\s+File "([^"]+)", line (\d+), in (\S+)')
_END = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Gone|Hung|NotRun))(?::\s*(.*))?$")


def clean(text: str) -> str:
    """Without paths, addresses, quoted words and his name."""
    text = str(text)
    text = re.sub(r"(?:https?|file|wss?)://\S+", "<address>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<e-mail>", text)
    text = re.sub(r"(['\"\u201c\u2018])(?:(?!\1)[^\u201d\u2019\n]){1,400}(?:\1|\u201d|\u2019)", "<text>", text)
    text = re.sub(r"(?:[A-Za-z]:[\\/]|\\\\|~[\\/]|/(?:home|Users|tmp|root)/)[^\n:;,)\]]*", "<path>", text)
    for name in {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), Path.home().name, platform.node()}:
        if len(name) > 2:
            text = re.sub(rf"\b{re.escape(name)}\b", "<name>", text, flags=re.I)
    return re.sub(r"\b(?:sk|hf|ghp|tvly|BSA)[-_][\w-]{8,}|\b[A-Fa-f0-9]{32,}\b", "<key>", text)[:300]


def faults(base) -> list[str]:
    """The last faults in the app's own log: when, where in the code, what kind. The newest last."""
    try:
        with (Path(base) / "logs" / "app.log").open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - TAIL))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out, at = [], ""
    for line in lines:
        if hit := _LINE.match(line):
            out.append(f"{hit[1]} {hit[3]}: {clean(hit[4])}")
            at = ""
        elif hit := _AT.match(line):
            p = Path(hit[1].replace("\\", "/"))
            at = f"{p.name}:{hit[2]}" if any(x in p.parts for x in ("core", "web", "tasks")) or p.name in ("main.py", "start.py") else at
        elif out and at and (hit := _END.match(line)):
            out[-1] += f" | {hit[1]} at {at}{': ' + clean(hit[2]) if hit[2] else ''}"
            at = ""
    return list(dict.fromkeys(out))[-MOST:]


def _card() -> str:
    try:
        said = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return said.stdout.strip().splitlines()[0][:120] if said.returncode == 0 and said.stdout.strip() else "no NVIDIA card found"
    except (OSError, subprocess.TimeoutExpired):
        return "no NVIDIA card found"


def text(base) -> str:
    got, check = hardware.read(), selfcheck.view()
    rows = [f"- {r['part']}: {r['how']}{' (' + clean(r['what']) + ')' if r['how'] == 'WRONG' else ''}" for r in check["rows"]]
    parts = ["## What went wrong", "(What did you do, what happened, and what did you expect?)", "", "## About this Symphony", f"- Symphony {which_copy.version(base)['version']}, {time.strftime('%Y-%m-%d')}",
             f"- {platform.system()} {platform.release()} ({platform.version()}), Python {platform.python_version()}", f"- Card: {_card()}", f"- Memory: {(got.get('ram') or {}).get('total', 'unknown')} GB", "",
             "## Check Symphony", *(rows or ["- not run"]), "", "## Last faults in the log", *([f"- {x}" for x in faults(base)] or ["- none"])]
    return "\n".join(parts)
