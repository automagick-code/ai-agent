"""Does a text name files that do not exist? A small model sometimes makes up a path, and a made-up path in memory misleads it
for weeks. So what is kept for later jobs is checked against the disk first."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import textfile

_FULL = re.compile(r"(?<![\w/\\])([A-Za-z]:\\(?:[^\s\\/:*?\"'<>|,;()`]+\\?)+)")
_NAME = re.compile(r"(?<![\w.*{/\\-])((?:[\w.\-]+[\\/])*[\w\-]+\.(?:py|pyw|js|ts|tsx|jsx|css|html|bat|ps1|cmd|json|toml|db|sqlite|md|txt|ini|yaml|yml|exe))(?![\w(])")
_names: dict[str, tuple[float, set]] = {}


def _inside(root: Path) -> set[str]:
    at, names = _names.get(str(root), (0.0, set()))
    if names and time.monotonic() - at < 60:
        return names
    names, started = set(), time.monotonic()
    for folder, inner, files in os.walk(root):
        inner[:] = [d for d in inner if d not in (textfile.SKIP - {"python3152", "runtime", "_old", "_ready"})]
        names |= {f.lower() for f in files}
        if time.monotonic() - started > 5 or len(names) > 100_000:
            return set()                    # too big to be sure: then nothing is called made up
    _names[str(root)] = (time.monotonic(), names)
    return names


def invented(text: str, root: str | Path | None) -> list[str]:
    """The full paths and file names in text that are not there."""
    out = []
    if os.name == "nt":
        for path in _FULL.findall(str(text)):
            path = path.rstrip(".\\")
            if len(path) > 3 and not Path(path).exists():
                out.append(path)
    if root and Path(root).is_dir():
        have = _inside(Path(root))
        for name in _NAME.findall(_FULL.sub(" ", str(text))) if have else ():
            if re.split(r"[\\/]", name)[-1].lower() not in have:
                out.append(name)
    return list(dict.fromkeys(out))[:8]
