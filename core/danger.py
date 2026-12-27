"""A safety net for terminal commands: does it delete, and does it look dangerous?

It reads the command and any script file the command names. It catches honest mistakes,
not a determined or disguised script.
"""
from __future__ import annotations

import re
from pathlib import Path

DELETE = re.compile(
    r"(?<![\w.\-])(del|erase|rmdir|rd|rm|remove-item|diskpart)(?![\w\-])|shutil\.rmtree|os\.(remove|unlink|rmdir)"
    r"|\.unlink\(|\.rmdir\(|\brmtree\(|git\s+(clean|reset\s+--hard)|robocopy\b[^\n]*/(mir|purge)", re.I)
# inside a .py file only Python calls and quoted shell commands count ("del x" is ordinary Python)
PY_DELETE = re.compile(r"shutil\.rmtree|os\.(remove|unlink|rmdir)|\.unlink\(|\.rmdir\(|\brmtree\(|[\"'](del|erase|rmdir|rd|rm)[ \"']", re.I)
SYSTEM = re.compile(r"[a-z]:[\\/]+(windows|program files|programdata)|system32|%windir%|%systemroot%|\$env:windir"
                    r"|[a-z]:[\\/]+users[\\/]*[\"'*\s]*($|[&|])", re.I | re.M)
ALWAYS = [
    (re.compile(r"(?<![\w.\-])format(\.com)?\s+[a-z]:|(?<![\w.\-])diskpart(?![\w\-])|\bbcdedit\b", re.I), "can erase or break a drive"),
    (re.compile(r"\breg(\.exe)?\s+delete\b", re.I), "deletes Windows registry entries"),
    (re.compile(r"(?<![\w.\-])shutdown(\.exe)?\s+[/\-]", re.I), "shuts down or restarts the computer"),
    (re.compile(r"(?<![\w.\-])(del|erase|rmdir|rd|rm|remove-item)\b[^\n&|]*?[\s\"']([a-z]:[\\/]*|~|[\\/]|%userprofile%)[\\/]*\*?[\"']?\s*($|[&|])", re.I | re.M),
     "deletes a whole drive or your user folder"),
]
SCRIPT = re.compile(r"\"([^\"\n]+\.(?:py|bat|cmd|ps1|sh))\"|([^\s\"'&|<>]+\.(?:py|bat|cmd|ps1|sh))(?![\w])", re.I)


def scripts(command: str, cwd: Path) -> list[tuple[str, str]]:
    found = []
    for match in SCRIPT.finditer(command):
        name = match[1] or match[2]
        path = Path(name) if Path(name).is_absolute() else cwd / name
        try:
            if path.is_file() and path.stat().st_size < 500_000:
                found.append((name, path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    return found


def inspect(command: str, cwd: Path) -> tuple[bool, list[str], list[str]]:
    """Returns (deletes, warnings, the lines that caused it)."""
    deletes, warnings, lines = False, [], []
    for name, text in [("command", command)] + scripts(command, cwd):
        pattern = PY_DELETE if name.lower().endswith(".py") else DELETE
        hits = [line.strip()[:200] for line in text.splitlines() if pattern.search(line)]
        if hits:
            deletes = True
            lines += [f"{name}: {line}" for line in hits[:5]]
            if SYSTEM.search(text):
                warnings.append("deletes and mentions Windows system folders")
        warnings += [why for pattern, why in ALWAYS if pattern.search(text)]
    if re.search(r"config[\\/]+settings\.json", command, re.I):
        warnings.append("touches this app's settings")
    return deletes, list(dict.fromkeys(warnings)), lines
