"""Toolkits: extra help that switches itself on for one kind of work. Each is a small file in core/toolkits:
tools (only listed while the toolkit is not off), instructions (added to the note under the newest message, never to
the start of the prompt, so the model's cache stays valid) and prefer (which memories to put first).
A file with the same name in config/toolkits wins, so it can be changed without touching the program."""
from __future__ import annotations

import json
from pathlib import Path

from .code import index

MODES = ("auto", "on", "off")
RECENT = 60          # messages looked back through for signs of the work


def mode(settings: dict) -> str:
    saved = settings.get("coding_help")
    return saved if saved in MODES else "auto"


def load(base: Path, name: str = "coding") -> dict:
    for path in (base / "config" / "toolkits" / f"{name}.json", Path(__file__).parent / "toolkits" / f"{name}.json"):
        try:
            kit = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(kit, dict):
                return kit
        except (OSError, ValueError):         # missing or broken: use the built-in one
            continue
    return {}


def is_code(text) -> bool:
    return Path(str(text or "").strip().strip("\"'")).suffix.lower() in index.CODE


def touches_code(name: str, args: dict) -> bool:
    """Is this tool call work on code?"""
    if name == "code":
        return True
    if name in ("read_file", "write_file", "edit_file", "search_files"):
        return is_code(args.get("path"))
    return name == "run_command" and any(is_code(w) for w in str(args.get("command", "")).split())


def working_on_code(messages: list) -> bool:
    for m in messages[-RECENT:]:
        for c in m.get("tool_calls") or []:
            call = c.get("function") or {}
            try:
                args = json.loads(call.get("arguments") or "{}")
            except ValueError:
                continue
            if isinstance(args, dict) and touches_code(str(call.get("name")), args):
                return True
    return False


def holds_code(folder) -> bool:
    """A quick look (this folder and the ones in it) for code files."""
    try:
        root = Path(folder)
        for place in [root] + [p for p in sorted(root.iterdir()) if p.is_dir() and not p.name.startswith(".")
                               and p.name not in index.SKIP][:40]:
            if any(p.suffix.lower() in index.PY | index.JS for p in place.iterdir() if p.is_file()):
                return True
    except OSError:
        pass
    return False


class Coding:
    """The coding toolkit for one reply. folder: the project's folder, or None."""

    def __init__(self, base: Path, settings: dict, folder=None) -> None:
        self.mode, self.kit = mode(settings), load(base)
        self.folder_has_code = self.mode == "auto" and bool(folder) and holds_code(folder)

    def active(self, messages: list) -> bool:
        return self.mode == "on" or (self.mode == "auto" and (self.folder_has_code or working_on_code(messages)))

    def note(self, messages: list) -> str:
        return "\n".join(str(x) for x in self.kit.get("instructions") or []) if self.active(messages) else ""

    def prefer(self, messages: list) -> tuple:
        return tuple(self.kit.get("prefer") or ()) if self.active(messages) else ()

    def tools(self, specs: list) -> list:
        """Leaves this toolkit's tools out when it is switched off."""
        if self.mode != "off":
            return specs
        mine = set(self.kit.get("tools") or ["code"])
        return [s for s in specs if s["function"]["name"] not in mine]
