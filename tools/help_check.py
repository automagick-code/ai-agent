"""Is the help still true? Each page of help/ names the files it describes; docs/HELP.md keeps their fingerprint and the version in which somebody read both side by side. When one of the files changes, the page has to be looked at again.
python -m tools.help_check          what has to be looked at, and what has no page yet
python -m tools.help_check NAME ... it was looked at (all = every page)"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import help_pages  # noqa: E402

LIST = ROOT / "docs" / "HELP.md"
_ROW = re.compile(r"^\| ([\w-]+) \| .* \| ([\d.]+) \| ([0-9a-f]{16}) \|$", re.M)


def kept() -> dict:
    return {m[1]: (m[2], m[3]) for m in _ROW.finditer(LIST.read_text(encoding="utf-8"))} if LIST.is_file() else {}


def wanted(root=ROOT) -> list[str]:
    """The names of all pages of the settings."""
    text = (Path(root) / "static" / "js" / "nav.js").read_text(encoding="utf-8")
    return [n for n in re.findall(r'\["([A-Z][^"]*)", "[a-z-]+", "', text) if n != "Bench"]


def state(root=ROOT) -> dict:
    """{again: pages whose files changed, new: never looked at, missing: pages of the settings without help}"""
    old, pages = kept(), help_pages.pages(root)
    return {"again": [p["id"] for p in pages if p["id"] in old and old[p["id"]][1] != help_pages.mark(root, p)], "new": [p["id"] for p in pages if p["id"] not in old],
            "missing": [n for n in wanted(root) if n not in {p["opens"] for p in pages}]}


def write(names: list[str]) -> None:
    old, version = kept(), json.loads((ROOT / "version.json").read_text(encoding="utf-8"))["version"]
    rows = []
    for p in help_pages.pages(ROOT):
        at = (version, help_pages.mark(ROOT, p)) if p["id"] in names or "all" in names else old.get(p["id"])
        if at:
            rows.append(f"| {p['id']} | {p['title']} | {at[0]} | {at[1]} |")
    LIST.write_text("# The help: which page was checked when\nMade by `tools/help_check.py`, do not edit. A page is only ticked by somebody who read the page AND the files it names.\n\n| Page | Title | Checked in | Fingerprint |\n|---|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    if sys.argv[1:]:
        write(sys.argv[1:])
    for what, names in state().items():
        print(f"{ {'again': 'Look again', 'new': 'Never looked at', 'missing': 'No page yet'}[what]} ({len(names)}): {', '.join(names) or '-'}")
