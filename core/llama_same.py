"""ONE llama.cpp FOR BOTH COPIES (his word, 01-01 20:30 to 20:42). The workshop uses the program, the folder and the model settings of his own copy, so a test there counts here too. No second set of versions on the disk.
- His copy writes them into llama-yours.json beside the files of core/shared_model.py, only when something changed. The file stays when his copy is closed.
- The workshop only reads: it never fetches, changes or deletes anything in his folder, and never changes his settings.
- A folder or a llama-server chosen in the workshop itself stands above it; then it goes its own way, as before."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import which_copy

_now = {"on": False, "text": ""}                      # on: the app itself runs (main.py), not a test of the code
log = logging.getLogger(__name__)
NO = "The workshop uses Symphony's llama.cpp and model settings. Change them in Symphony."


def begin() -> None:
    _now["on"] = True


def _file() -> Path:
    from . import shared_model
    return shared_model.folder() / "llama-yours.json"


def _read(file: Path) -> dict:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def tell(app) -> None:
    """His copy says what it uses. Written only when it is not the same as before."""
    if not _now["on"] or which_copy.workshop(app.base):
        return
    from . import llama_builds
    exe = app.server_path()
    if not exe or not Path(exe).is_file():
        return
    text, file = json.dumps({"exe": str(Path(exe).resolve()), "folder": str(llama_builds.home(app.base).resolve()), "settings": app.model_config._data()}), _file()
    if text == _now["text"] and file.is_file():
        return
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.with_suffix(".tmp").write_text(text, encoding="utf-8")
        os.replace(file.with_suffix(".tmp"), file)
        _now["text"] = text
    except OSError as exc:                            # read by the workshop at this very moment: two seconds later again
        log.debug("llama-yours.json: %s", exc)


def chosen(base) -> str:
    """The folder he chose for the versions in this copy, "" = none."""
    return str(_read(Path(base) / "config" / "settings.json").get("llama_dir") or "").strip()


def his_folder(base, path) -> bool:
    """Is this the folder of his own copy, seen from the workshop?"""
    told = _read(_file()).get("folder") if _now["on"] and which_copy.workshop(base) else ""
    return bool(told) and os.path.normcase(os.path.abspath(told)) == os.path.normcase(os.path.abspath(path))


def follows(base) -> dict:
    """{exe, folder, settings} of his copy when the workshop uses them, else {}."""
    if not _now["on"] or not which_copy.workshop(base) or chosen(base) or str(_read(Path(base) / "config" / "settings.json").get("server_path") or "").strip():
        return {}
    said = _read(_file())
    try:
        return said if Path(said["exe"]).is_file() and Path(said["folder"]).is_dir() and isinstance(said["settings"], dict) else {}
    except (KeyError, TypeError, OSError):
        return {}
