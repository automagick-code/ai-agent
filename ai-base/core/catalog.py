"""Reads the settings catalog (catalog/*.json) and checks it for mistakes."""
from __future__ import annotations

import json
from pathlib import Path

CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"
TYPES = {"switch", "bool", "choice", "int", "float", "text", "path"}


def load(folder: Path = CATALOG_DIR) -> list[dict]:
    """Groups in display order: {name, title, order, settings: [...]}."""
    groups = []
    for file in sorted(Path(folder).glob("*.json")):
        try:
            group = json.loads(file.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"{file.name} is not valid JSON: {exc}") from exc
        group["name"] = file.stem
        help_file = file.parent / "help" / file.name
        texts = json.loads(help_file.read_text(encoding="utf-8")) if help_file.is_file() else {}
        for entry in group["settings"]:
            entry["help"] = texts.get(entry.get("id"), "")
        groups.append(group)
    return sorted(groups, key=lambda g: g.get("order", 999))


def settings(groups: list[dict]) -> list[dict]:
    return [entry for group in groups for entry in group["settings"]]


def check(groups: list[dict]) -> list[str]:
    """Plain-language problems, each naming the file and setting. Empty list means fine."""
    problems, ids, flags = [], set(), set()
    for group in groups:
        for e in group["settings"]:
            where = f"{group['name']}.json: {e.get('id', '?')}"
            lacking = [k for k in ("id", "label", "flag", "type", "default_text") if k not in e]
            if lacking:
                problems.append(f"{where}: missing {', '.join(lacking)}")
                continue
            if e["type"] not in TYPES:
                problems.append(f"{where}: unknown type {e['type']}")
            if e["type"] == "choice" and not e.get("choices"):
                problems.append(f"{where}: choice needs a choices list")
            if e["type"] == "bool" and not e.get("off_flag"):
                problems.append(f"{where}: bool needs off_flag (or use type switch)")
            if e["id"] in ids:
                problems.append(f"{where}: id used twice")
            if e["flag"] in flags:
                problems.append(f"{where}: flag used twice")
            ids.add(e["id"])
            flags.add(e["flag"])
    return problems
