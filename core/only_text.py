"""A COMMAND THAT ONLY WRITES A NOTE (his picture 01-01 16:40): "Add-Content ignore_urls.txt 'sold out | https://...'" was held up as "opens your browser", because the rules read the words of the note as if they were a command.
bare() gives the command without the words it writes, but only when it can do nothing else: PowerShell, nothing but writing, into a file that no program runs, and nothing in the words that PowerShell would work out. In doubt the command stays as it is."""
from __future__ import annotations

import re

from . import shell

_HERE = re.compile(r"@'.*?\n'@|@\"[^\n]*\n(?:(?!\$\(|`).)*?\n\"@", re.S)
_TEXT = re.compile(r"'(?:[^']|'')*'|\"[^\"$`]*\"", re.S)
_NOTE = r"(?:\x01\d+\x01|[^\s\x01;|&<>(){}$`,@]+)"
_VERB = r"(?:Add-Content|Set-Content|Out-File)"
_OPT = r"(?:\s+-(?:Encoding\s+[\w-]+|NoNewline|Force|Append))"
_WRITES = re.compile(rf"\s*(?:{_VERB}{_OPT}*(?:\s+-(?:Literal)?(?:File)?Path)?\s+(?P<a>{_NOTE}){_OPT}*(?:\s+-Value)?\s+\x01\d+\x01{_OPT}*"
                     rf"|\x01\d+\x01\s*\|\s*{_VERB}{_OPT}*(?:\s+-(?:Literal)?(?:File)?Path)?\s+(?P<b>{_NOTE}){_OPT}*)\s*", re.I)
_KINDS = (".txt", ".md", ".csv", ".tsv", ".log")


def bare(command: str, wanted: str = "auto") -> str:
    """wanted: the setting run.shell."""
    text = str(command)
    if "\x01" in text or not re.search(r"\b" + _VERB, text, re.I) or shell.choose(text, wanted) != "powershell":
        return text
    text, whole = shell.mended(text), text
    kept: list[str] = []

    def put(m: re.Match) -> str:
        kept.append(m[0])
        return f"\x01{len(kept) - 1}\x01"
    rest, said = _TEXT.sub(put, _HERE.sub(put, text)), []
    for part in re.split(r"[;\n]", rest):
        if not part.strip():
            continue
        m = _WRITES.fullmatch(part)
        name = (m["a"] or m["b"]) if m else ""
        if name.startswith("\x01"):
            name = kept[int(name.strip("\x01"))]
        if not name.strip("'\"").lower().endswith(_KINDS) or "\n" in name:
            return whole
        said.append(f"Set-Content {name} 'text'")
    return "\n".join(said) or whole
