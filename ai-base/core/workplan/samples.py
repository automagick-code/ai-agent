"""A program that reads what ANOTHER program prints needs a real sample of that output before its tests are written (12-21: a parser for
nvidia-smi was tested against an invented listing; the tests passed, the program failed on the real one). The app sees such a request,
puts a step in front, and keeps the sample itself, word for word."""
from __future__ import annotations

import re

_PROGRAMS = ("nvidia-smi", "git", "ffmpeg", "ffprobe", "ping", "ipconfig", "tasklist", "netstat", "wmic", "systeminfo", "docker", "npm", "node",
             "pip", "powershell", "curl", "robocopy", "schtasks", "netsh", "diskpart", "driverquery", "typeperf", "winget", "choco", "whisper",
             "llama-server", "llama-cli", "llama-bench", "ollama", "yt-dlp", "7z", "rclone", "sensors", "smartctl", "df", "du", "ps", "top", "lscpu", "tree", "adb")
_NAMES = "|".join(re.escape(p) for p in sorted(_PROGRAMS, key=len, reverse=True))
_PLAIN = {"git", "node", "tree", "top", "pip", "docker", "npm", "ping"}          # also ordinary words: they count only next to "output", "run" ...
_READS = re.compile(rf"\b(?:read|reads|reading|parse|parses|parsing|show|shows|call|calls|calling|run|runs|running|query|queries|use|uses|using|via|from|with|wrap|wraps|around)\s+"
                    rf"(?:the\s+|what\s+)?(?:output\s+of\s+|results?\s+of\s+)?[`\"']?({_NAMES})(?:\.exe)?\b(?!\.\w)", re.I)
_OUTPUT = re.compile(rf"\b({_NAMES})(?:\.exe)?[`\"']?(?:'s)?\s+(?:[\w-]+\s+)?(?:output|prints?|reports?|shows|says|lists)\b|\boutput\s+(?:of|from)\s+[`\"']?({_NAMES})\b", re.I)
_MAKES = re.compile(r"\b(?:write|build|create|make|add|implement|extend|need|want|fix)\b", re.I)
_BUILT = re.compile(r"\b(?:script|tool|program|function|method|module|class|parser|monitor|command|app|feature|dashboard|\w+\.(?:py|js|ts|ps1))\b", re.I)


def program(message: str) -> str:
    """The other program whose output the asked code reads, or ""."""
    text = str(message or "")
    if not (_MAKES.search(text) and _BUILT.search(text)):
        return ""
    hit = _OUTPUT.search(text)
    if hit:
        return (hit[1] or hit[2]).lower()
    for hit in _READS.finditer(text):
        name = hit[1].lower()
        if name in _PLAIN and not re.search(r"\b(?:pars|output|print|reads?\s|calls?\s|quer)", text, re.I):
            continue
        return name
    return ""


def title(name: str) -> str:
    return (f"Get a real sample of what {name} prints: run {name} once with run_command, the way the new code will call it (only reading, nothing that changes "
            f"anything). The app keeps the output word for word for the code and the tests. If {name} is not on this PC: a real example from its documentation or help")


def put(rows: list[tuple], message: str) -> list[tuple]:
    """The step goes in front of the first step that designs or writes."""
    name = program(message)
    if not name:
        return rows
    at = next((i for i, r in enumerate(rows) if r[0] in ("decide", "change", "write")), None)
    if at is None or not any(r[0] in ("change", "write") for r in rows):
        return rows
    return [*rows[:at], ("check", title(name), "", {"sample": name}), *rows[at:]]


def body(raw: str) -> str:
    """The output itself, without the app's own lines around it."""
    text = re.sub(r"\A\[[^\n]*\]\n", "", str(raw or ""))
    text = re.split(r"\n\[(?:Files|You ran|Automatic|It ended|app note)\b", text, maxsplit=1)[0]
    return re.sub(r"\nexit code -?\d+\s*\Z", "", text).strip()


def shown(kept: list[dict]) -> str:
    """For the note of the later steps."""
    return "\n\n".join(f"REAL OUTPUT of {s['program']} (kept by the app, word for word; from: {s['what']})\n{s['text']}" for s in kept if s.get("text"))
