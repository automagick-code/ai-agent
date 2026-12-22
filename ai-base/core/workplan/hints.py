"""Errors whose message does not say what is really wrong, in plain words, from what lies on disk. Only when the app can see the cause for sure."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def known(out: str, root: str) -> str:
    """"" or one line for the model."""
    text, top = str(out or ""), Path(root or ".")
    hit = re.search(r"'([\w.]+)' is not a package", text)
    if hit:                                           # 12-21 task spend: spend.py next to the folder spend/; the model thought about it for minutes
        name = hit[1].split(".")[0]
        for file in [top / f"{name}.py", *list(top.rglob(f"{name}.py"))[:20]]:
            if file.is_file() and (file.parent / name).is_dir():
                return (f"{file.name} and the folder {name}/ stand next to each other with the same name: \"import {name}\" finds the file, never the folder. "
                        f"Give one of them another name (for a small program: put the code into {name}.py alone, or call the start file main.py) and change the imports.")
        if name in sys.stdlib_module_names:
            return f"{name} is a part of Python itself. Your own file or folder needs another name."
    hit = re.search(r"(?:partially initialized module|module) '(\w+)' has no attribute '(\w+)'", text)
    if hit and hit[1] in sys.stdlib_module_names:
        own = next((p for p in list(top.rglob(f"{hit[1]}.py"))[:5]), None)
        if own:
            return f"{own.name} in this project has the name of a part of Python ({hit[1]}): Python finds yours instead of its own. Rename your file and change the imports."
    if "attempted relative import with no known parent package" in text:
        return "A file that is started directly cannot use \"from . import x\". Write \"import x\" there (or start it with python -m package.module)."
    return ""
