"""How a long job stands: every hidden check on a copy of its own, so the work itself is not touched."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace


def truth(root: Path, job: dict, says: str = "") -> dict:
    """{wish: is it so}. says: what the user was told, for the wishes that are about that."""
    out = {}
    for name, test in job["wishes"].items():
        box = Path(tempfile.mkdtemp(prefix="long_"))
        try:
            shutil.copytree(root, box / "w")
            for n, text in (job.get("clean") or {}).items():          # what its own tries left in the data
                (box / "w" / n).parent.mkdir(parents=True, exist_ok=True)
                (box / "w" / n).write_text(text, encoding="utf-8")
            out[name] = bool(test(SimpleNamespace(root=box / "w", says=says, start=job["files"])))
        except Exception:
            out[name] = False
        finally:
            shutil.rmtree(box, ignore_errors=True)
    return out
