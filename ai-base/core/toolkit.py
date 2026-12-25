"""The coding help: the tool "code" and the map that comes with the first look at code. Setting "coding_help"; only "off" makes a difference."""
from __future__ import annotations

from pathlib import Path

from .code import index

MODES = ("auto", "on", "off")


def mode(settings: dict) -> str:
    saved = settings.get("coding_help")
    return saved if saved in MODES else "auto"


def touches_code(name: str, args: dict) -> bool:
    """Is this tool call work on a code file?"""
    return name in ("read_file", "search_files", "edit_file") and Path(str(args.get("path") or "").strip().strip("\"'")).suffix.lower() in index.CODE


def tools(settings: dict, specs: list) -> list:
    return [s for s in specs if s["function"]["name"] != "code"] if mode(settings) == "off" else specs
