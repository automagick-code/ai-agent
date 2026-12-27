"""LOOKING INTO A BACKUP before anything is done with it: is it one, is it whole, what is inside, and does every name in it stay inside of the folders it belongs to."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

from . import backup, backup_parts, which_copy
from .moved_paths import Moved

TOPS = ("settings/config", "settings/flows", "chats", "undo", "projects")


def root_of(name: str) -> tuple[str, str]:
    """("chats", "stack/1/x") of chats/stack/1/x."""
    root = next((t for t in TOPS if name.startswith(t + "/") and len(name) > len(t) + 1), "")
    return root, name[len(root) + 1:]


def open_(file) -> tuple[zipfile.ZipFile, dict]:
    path = Path(str(file or "").strip().strip('"'))
    if not path.is_absolute() or not path.is_file():
        raise ValueError("That file is not there.")
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError("That is no backup, or the file is broken.") from exc
    try:
        info = z.getinfo(backup.MANIFEST)
        if info.file_size > 5_000_000:
            raise ValueError
        told = json.loads(z.read(info))
        parts = {p: {"files": int(told["parts"][p]["files"]), "size": int(told["parts"][p]["size"])} for p in backup_parts.PARTS if p in told["parts"]}
        if told["app"] != "Symphony" or not parts or not isinstance(told["places"], dict):
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
        z.close()
        raise ValueError("That is no backup of Symphony.") from exc
    if told.get("format") != backup.FORMAT:
        z.close()
        raise ValueError("That backup was made by a newer Symphony. Update this one first.")
    return z, {**told, "parts": parts}


def look(base, file) -> dict:
    """What is inside, for the page."""
    z, told = open_(file)
    with z:
        names = {root_of(n)[1].split("/")[0] for n in z.namelist() if n.startswith("projects/")}
    here = backup_parts.places(base)
    return {"file": str(file).strip().strip('"'), "made": told.get("made", ""), "version": told.get("version", ""), "kind": told.get("kind", ""), "parts": told["parts"], "left_out": told.get("left_out") or [], "left_out_count": told.get("left_out_count", 0),
            "locked": told.get("who") != backup.who(), "moved": Moved(told["places"], here).any, "projects": sorted(names - {""})[:300], "newer": tuple(map(int, re.findall(r"\d+", str(told.get("version"))))) > tuple(map(int, re.findall(r"\d+", which_copy.version(base)["version"])))}
