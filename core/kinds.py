"""What does a terminal command do? Reads the command and the scripts it starts, and names the kinds of work in it
(the rows of options.ACTS) and the places it touches. It catches honest mistakes, not a disguised script."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import danger, places

_S, _E = r"(?:^|(?<=[\s;&|(\"'/\\]))", r"(?=$|[\s;&|)\"'])"      # a word of its own, also after a folder


def _w(pattern: str) -> re.Pattern:
    return re.compile(_S + r"(?:" + pattern + r")" + _E, re.I | re.M)


_EXE = r"(?:\.exe|\.cmd|\.bat)?"
SHELL = {
    "commit": _w(r"git" + _EXE + r"\s+(?:-\S+\s+(?:\S+\s+)?)*(?:commit|add|merge|rebase|cherry-pick|tag|init|stash)"),
    "discard": re.compile(r"git(?:\.exe)?\s+[^\n;&|]*?(?:reset\s+[^\n;&|]*--hard|clean\s+-\w*f|checkout\s+(?:[^\n;&|]*\s)?--\s|checkout\s+\.(?:\s|$)"
                          r"|restore\s+(?!--staged)|stash\s+(?:drop|clear)|branch\s+-D|push\s+[^\n;&|]*(?:--force|\s-f\b)|filter-branch|gc\s+--prune=now)", re.I),
    "send": re.compile(r"\bgit(?:\.exe)?\s+(?:-\S+\s+\S+\s+)*push\b|\bgh\s+(?:pr|issue|release|gist|repo)\s+(?:create|comment|edit|delete|merge|close|upload)"
                       r"|\bcurl\b[^\n;|]*?\s(?:-d|-F|-T|--data\S*|--form\S*|--upload-file|--json|-X\s*(?:POST|PUT|PATCH|DELETE))(?=[\s=\"'@]|$)"
                       r"|\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b[^\n;|]*-Method\s+[\"']?(?:Post|Put|Patch|Delete)|\b(?:scp|sftp|ftp|rclone|twine\s+upload|npm\s+publish|Send-MailMessage)\s", re.I),
    "download": re.compile(r"\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|bitsadmin|aria2c)(?:\.exe)?\s|\bgit(?:\.exe)?\s+clone\b", re.I),
    "packages": re.compile(r"\b(?:pip3?|pipx|uv\s+pip|conda|poetry|npm|pnpm|yarn|cargo|gem|dotnet\s+tool)(?:\.exe|\.cmd)?\s+(?:\S+\s+)?(?:install|uninstall|add|remove|update|upgrade|i|ci)\b", re.I),
    "install": re.compile(r"\b(?:winget|choco|scoop)(?:\.exe)?\s+(?:install|uninstall|upgrade|remove|update)\b|\bmsiexec\b|\.msi(?:x|xbundle)?\b"
                          r"|\b(?:Add|Remove)-AppxPackage\b|\b(?:Install|Uninstall)-(?:Package|Program)\b|[\w\-.]*(?:setup|installer|unins\d*)[\w\-.]*\.exe\b", re.I),
    "admin": re.compile(r"\brunas\b|-Verb\s+[\"']?RunAs|\b(?:gsudo|sudo|sfc|dism|bcdedit|netsh|takeown|icacls|pnputil|auditpol|secedit)(?:\.exe)?\s"
                        r"|\bsc(?:\.exe)?\s+(?:create|config|delete|start|stop)\b|\bnet(?:\.exe)?\s+(?:user|localgroup|start|stop|share)\b"
                        r"|\bschtasks(?:\.exe)?\s[^\n]*/(?:create|delete|change)|\b(?:New|Set|Start|Stop|Remove|Restart)-Service\b"
                        r"|\b(?:Register|Unregister)-ScheduledTask\b|\bSet-ExecutionPolicy\b[^\n]*LocalMachine|\b(?:New|Remove|Set)-LocalUser\b|\b(?:Set|Add)-MpPreference\b", re.I),
    "registry": re.compile(r"\breg(?:\.exe)?\s+(?:add|delete|import|copy|restore|load|unload)\b|\bregedit\b"
                           r"|\b(?:Set|New|Remove|Rename|Clear)-Item(?:Property)?\b[^\n;|]*\b(?:HKLM|HKCU|HKCR|HKU|Registry)(?:\\|:)|\bsetx\b", re.I),
    "stop": re.compile(r"\b(?:taskkill|Stop-Process|tskill|pkill|killall)\b|\bwmic\s+process\b[^\n]*(?:delete|terminate)", re.I),
    "power": re.compile(r"(?<![\w.\-])format(?:\.com)?\s+[a-z]:|\b(?:diskpart|Clear-Disk|Format-Volume|Initialize-Disk|Remove-Partition)\b"
                        r"|(?<![\w.\-])shutdown(?:\.exe)?\s+[/\-]|\b(?:Restart|Stop)-Computer\b|\bcipher\s+/w", re.I),
}
PY = {
    "send": re.compile(r"\brequests\.(?:post|put|patch|delete)\(|\bhttpx\.(?:post|put|patch|delete)\(|\bsmtplib\b|method\s*=\s*[\"'](?:POST|PUT|PATCH|DELETE)", re.I),
    "download": re.compile(r"\burlretrieve\(|\brequests\.get\(|\bhttpx\.get\(|\burlopen\(", re.I),
    "registry": re.compile(r"\bwinreg\.(?:SetValue|CreateKey|DeleteKey|DeleteValue)", re.I),
    "stop": re.compile(r"\bos\.kill\(|\.terminate\(\)[^\n]*psutil|psutil[^\n]*\.(?:kill|terminate)\(", re.I),
}
_RUNS = re.compile(r"subprocess|os\.system|Popen|popen\(|check_output|check_call", re.I)
_INLINE = re.compile(r"\b(?:python[\w.]*|py|node|pwsh|powershell)(?:\.exe)?[\"']?\s+(?:-\S+\s+)*(?:-c|-e|-command|-encodedcommand)\b", re.I)
_PATH = re.compile(r"\"([A-Za-z]:[\\/][^\"\n]*|/[^\"\n]+|~[\\/][^\"\n]*)\"|'([A-Za-z]:[\\/][^'\n]*|/[^'\n]+|~[\\/][^'\n]*)'"
                   r"|(?<![\w/:.\\])([A-Za-z]:[\\/][^\s\"'|<>;&,)]*|~[\\/][^\s\"'|<>;&,)]*|/[\w.\-]+/[^\s\"'|<>;&,)]*)")
_VARS = {"%windir%": "C:/Windows", "%systemroot%": "C:/Windows", "$env:windir": "C:/Windows", "$env:systemroot": "C:/Windows",
         "%programfiles%": "C:/Program Files", "$env:programfiles": "C:/Program Files", "%programdata%": "C:/ProgramData",
         "$env:programdata": "C:/ProgramData", "%appdata%": "~/AppData/Roaming", "$env:appdata": "~/AppData/Roaming",
         "%localappdata%": "~/AppData/Local", "$env:localappdata": "~/AppData/Local", "%userprofile%": "~", "$env:userprofile": "~", "$home": "~"}
_WRITES = re.compile(r"(?<![\w.\-])(?:copy|xcopy|robocopy|move|ren|rename|mkdir|md|mklink|attrib|cp|mv|ni|sc|Set-Content|Add-Content|Out-File|New-Item|Copy-Item|Move-Item"
                     r"|Rename-Item|Set-Item|Clear-Content|Expand-Archive|Compress-Archive|tar|7z)(?![\w\-])|(?<![\d&=\-])>{1,2}(?!\s*(?:nul\b|\$null|&))"
                     r"|\bopen\([^)\n]*[\"'][wax]b?\+?[\"']|\.write_(?:text|bytes)\(|shutil\.(?:copy|move)", re.I)

_KEYS = re.compile(r"\bsecret_box\b[^\n]*\bopen_|CryptUnprotectData|\boutside_keys\b[^\n]*\bkey\b|\bcredentials\.json\b", re.I)      # the app's own keys for outside services (core/outside_keys.py)


def _flat(line: str) -> str:
    """["git", "push"] reads like git push."""
    return re.sub(r"[\"',\[\]]+", " ", line)


def _unfold(text: str) -> str:
    for name, real in _VARS.items():
        if name in text.lower():
            text = re.sub(re.escape(name) + r"(?![\w])", lambda _m, real=real: real, text, flags=re.I)
    return text


def paths(text: str) -> list[str]:
    """The full paths a text names."""
    found = [a or b or c for a, b, c in _PATH.findall(_unfold(text))]
    return list(dict.fromkeys(p.rstrip(".,:") for p in found if len(p) > 2))[:60]


def _line(text: str, pattern: re.Pattern) -> str:
    return next((x.strip()[:200] for x in text.splitlines() if pattern.search(x)), text.strip()[:200])


_COPIES = re.compile(r"(?<![\w.\-])(?:copy|xcopy|robocopy|cp|Copy-Item|tar|7z|Expand-Archive|shutil\.copy\w*\()", re.I)


def _way(real: str, path: str, deletes: re.Pattern, code: bool = False) -> str:
    """What this line does to this path: delete, change or only read."""
    at = real.find(path)
    before, after = real[:at] if at >= 0 else "", real[at + len(path):] if at >= 0 else ""
    if not code and re.search(r"(?:^|[;&|(]|&&)\s*&?\s*[\"']?$", before):          # the program itself, not something it works on
        return "read"
    part = re.split(r"&&|\|\||[;|]", before)[-1] + path + re.split(r"&&|\|\||[;|]|(?<!\d)>", after)[0]      # only its own command
    if re.search(r"(?<![\d&=\-])>{1,2}\s*[\"']?$", before):
        return "change"
    part = re.sub(r"(?<![\d&=\-])>{1,2}[^;&|]*$", "", part) if path not in real[real.rfind(">"):] else part
    if deletes.search(part):
        return "delete"
    if not _WRITES.search(part):
        return "read"
    rest = part[part.find(path) + len(path):].strip(" \"'")
    if _COPIES.search(part) and re.search(r"(?:^|[\s\"',])[^\s/\-\"',][^\s]*", " " + rest) and re.sub(r"(?:^|\s)[/\-]\S+", "", rest).strip(" \"',)"):
        return "read"                 # copied from here; the target comes after it
    return "change"


_COPY = re.compile(r"(?:^|[;&|(]\s*)(?:(Copy-Item|cpi|cp|copy)\b(?=[^;&|\n]*\s-r\w*)|(xcopy|robocopy)(?:\.exe)?\b(?=[^;&|\n]*\s/(?:e|s|mir)\b))([^;&|\n]*)", re.I)
_WORD = re.compile(r"\"([^\"]*)\"|'([^']*)'|(\S+)")


def into_itself(command: str, cwd: Path) -> tuple[str, str] | None:
    """(from, to) when a whole folder is copied to a place inside of itself: Windows then copies the copy too, again and again, 1,368 folders deep (12-26 21:24, a backup before a change). None = fine."""
    for m in _COPY.finditer(_unfold(command)):
        robo = str(m[2] or "").lower() == "robocopy"
        words = [a or b or c for a, b, c in _WORD.findall(m[3])]
        if robo and any(w.lower() == "/xd" for w in words):
            continue
        plain = [w for w in words if not re.match(r"-\w|/\w+(?::\S*)?$", w)]
        if len(plain) < 2:
            continue
        a, b = (re.sub(r"[\\/]\*(?:\.\*)?$", "", w).replace("\\", "/") for w in plain[:2])
        a, b = (os.path.normcase(os.path.normpath(os.path.join(str(cwd), "." if w in ("*", "*.*") else w))) for w in (a, b))
        if b.startswith(a.rstrip("/\\") + os.sep):
            return plain[0], plain[1]
    return None


def look(command: str, cwd: Path) -> tuple[dict[str, str], list[tuple[str, str, str]]]:
    """({kind: the line that shows it}, [(path, change or delete or read, the line)])."""
    acts: dict[str, str] = {}
    touched: list[tuple[str, str, str]] = []
    texts = [("", command)] + danger.scripts(command, cwd)
    if len(texts) > 1 or _INLINE.search(command):
        acts["scripts"] = command.strip()[:200]
    for name, text in texts:
        code = name.lower().endswith((".py", ".pyw"))
        seen = "\n".join(_flat(x) for x in text.splitlines() if _RUNS.search(x)) if code else text
        label = f"{name}: " if name else ""
        if _KEYS.search(text):
            touched.append(("credentials.json", "read", label + _line(text, _KEYS)))
        for kind, pattern in SHELL.items():
            if pattern.search(seen):
                acts.setdefault(kind, label + _line(seen, pattern))
        for kind, pattern in (PY.items() if code or _INLINE.search(text) else ()):
            if pattern.search(text):
                acts.setdefault(kind, label + _line(text, pattern))
        deletes = danger.PY_DELETE if code else danger.DELETE
        if deletes.search(text):
            acts.setdefault("delete", label + _line(text, deletes))
        for line in text.splitlines():
            real = _unfold(line)
            for path in paths(line):
                way = _way(real, path, deletes, code)
                touched.append((path, way, label + line.strip()[:200]))
            for word in re.findall(r"[^\s\"'|<>;&,()]+", line) if not code else ():
                if re.match(r"[A-Za-z]:|[/\-~$%]", word) or set(word) <= set("*?.\\/") - {"."}:
                    continue                          # a full path (see above), or a switch
                here = cwd / word.replace("\\", "/")
                try:
                    there = "*" not in word and "?" not in word and here.exists()
                except (OSError, ValueError):
                    there = False
                if there or places.secret(word):
                    touched.append((str(Path(os.path.normpath(here))), _way(real, word, deletes), label + line.strip()[:200]))
    if "discard" in acts and "commit" in acts and not re.search(r"\b(?:commit|add|merge)\b", command):
        acts.pop("commit")
    if "send" in acts or "packages" in acts:
        acts.pop("download", None)
    return acts, touched
