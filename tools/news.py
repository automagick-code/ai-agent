"""A new version: python tools/news.py 0.32.0 "what is new" "and this". What stood in version.json goes to "past", each version with its own lines only (12-28: every version had carried the news of all before it, 64 lines). The same version again: the lines are added."""
from __future__ import annotations

import json
import sys
from pathlib import Path

FILE, KEEP = Path(__file__).resolve().parent.parent / "version.json", 40


def new(old: dict, version: str, lines: list[str]) -> dict:
    if old["version"] == version:
        return {**old, "news": [*old["news"], *(x for x in lines if x not in old["news"])]}
    return {"version": version, "news": lines, "past": [{"version": old["version"], "news": old["news"]}, *old.get("past", [])][:KEEP]}


if __name__ == "__main__":
    FILE.write_text(json.dumps(new(json.loads(FILE.read_text(encoding="utf-8")), sys.argv[1], sys.argv[2:]), ensure_ascii=False, indent=1), encoding="utf-8")
