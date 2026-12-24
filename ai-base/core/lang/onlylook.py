"""MAY FIND OUT RUN THIS? It only wants to see what happens when his program is started. So nothing is forbidden by name here (there are too many names: ri, rd, sc, iwr, python -c, curl -X POST ...):
only what is known to be a look is let through, everything else is refused with a word about what is possible. His settings are asked after that, as for every command."""
from __future__ import annotations

import re
from pathlib import Path

CHANGES = re.compile(r"(?<![\w.])-{0,2}(?:install|uninstall|deploy|publish|push|release|clean|reset|flush|drop|migrate|delete|del|remove|rm|purge|wipe|erase|send|upload|format|write|fix|force|overwrite|update|upgrade|init|commit|output|yes|y)(?![\w.])", re.I)
RUNS = {"python": (".py", ".pyw"), "python3": (".py", ".pyw"), "py": (".py", ".pyw"), "node": (".js", ".mjs", ".cjs"), "ruby": (".rb",), "perl": (".pl",), "php": (".php",), "bash": (".sh",), "sh": (".sh",)}
TESTS = ("unittest", "pytest")
WORDS = {"git": ("status", "log", "diff", "show", "blame"), "pip": ("list", "show", "freeze", "check"), "npm": ("test", "start", "ls", "run"), "cargo": ("run", "test", "check"), "go": ("run", "test", "vet"), "dotnet": ("run", "test")}
LISTS = {"dir", "ls", "type", "cat", "get-childitem", "get-content"}
HOW = "Here his program can only be started as he starts it, with one plain command (python app.py, python -m unittest, npm test, app.bat), without ; | & > $ and without anything that changes, sends or installs"


def _words(line: str) -> list[str] | None:
    """The words of the command; None when it is more than one plain command."""
    out, rest = [], line.strip()
    while rest:
        m = re.match(r"\"([^\"$`]*)\"(?=\s|$)|'([^']*)'(?=\s|$)|([^\s\"'`$;|&<>(){}@#%^,\[\]*?!]+)(?=\s|$)", rest)
        if not m:
            return None
        out.append(next(g for g in m.groups() if g is not None))
        rest = rest[m.end():].lstrip(" \t")
    return out


def _here(name: str, root, kinds=()) -> bool:
    """A file of his folder."""
    if not root or re.match(r"[\\/]{2}|\w{2,}:", name):
        return False
    try:
        top, path = Path(root).resolve(), Path(root, name.replace("\\", "/")).resolve()
        return path.is_relative_to(top) and path.is_file() and (not kinds or path.suffix.lower() in kinds)
    except (OSError, ValueError):
        return False


def why_not(command: str, root) -> str:
    """"" when it is only a look, else why it is not run."""
    line = re.sub(r"^\s*&\s+(?=[\"'.\w])", "", str(command or ""))      # PowerShell's sign for "start this"
    words = _words(line) if "\n" not in line.strip() and "\r" not in line.strip() else None
    if not words:
        return f"{str(command)[:120]!r} is not one plain command. {HOW}"
    first, rest = words[0], words[1:]
    name, no = re.sub(r"\.(?:exe|cmd)$", "", first.lower()), f"{str(command)[:120]!r} could change something. {HOW}"
    if CHANGES.search(" ".join(w for w in rest if not _here(w, root))):
        return no
    if len(rest) == 1 and rest[0].lower() in ("--version", "--help", "-version") and re.fullmatch(r"[\w.\-]+", first):
        return ""
    if name in RUNS:
        while rest and re.fullmatch(r"-(?:u|B|v|O|3(?:\.\d+)?)", rest[0]):
            rest = rest[1:]
        if rest[:1] == ["-m"]:
            return "" if name in ("python", "python3", "py") and len(rest) > 1 and rest[1] in TESTS else no
        return "" if rest and _here(rest[0], root, RUNS[name]) else f"{rest[0] if rest else command!r} is no program of this folder. {HOW}" if rest and not rest[0].startswith("-") else no
    if name in WORDS:
        return "" if rest and rest[0] in WORDS[name] else no
    if name in LISTS:                                 # what stands outside of his folder is nobody's business here
        return "" if all(w.startswith("-") or ".." not in w and not re.match(r"[\\/~]|\w+:", w) for w in rest) else no
    if name in TESTS:
        return ""
    if name == "java" and rest[:1] == ["-jar"]:
        return "" if len(rest) > 1 and _here(rest[1], root, (".jar",)) else no
    if name in ("powershell", "pwsh"):
        while rest and rest[0].lower() == "-noprofile":
            rest = rest[1:]
        return "" if len(rest) > 1 and rest[0].lower() == "-file" and _here(rest[1], root, (".ps1",)) else no
    return "" if _here(first, root, (".py", ".ps1", ".bat", ".cmd", ".exe", ".sh", "")) else no
