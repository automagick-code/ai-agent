"""Turns catalog + saved values into llama-server arguments.

The preview box and the Load button must BOTH use build_args().
"""
from __future__ import annotations

import re
import shlex
import subprocess
from typing import Any, Mapping

from .resolve import clean, resolve

SECRET_FLAGS = {"--api-key", "--hf-token", "-hft", "--connect-code"}


def active(entry: dict, context: Mapping[str, str]) -> bool:
    return all(context.get(k) == v for k, v in entry.get("only_when", {}).items())


def split_custom(text: str) -> list[str]:
    """Splits the custom-arguments box. Keeps Windows backslashes and removes quotes."""
    lex = shlex.shlex(text.replace("\n", " "), posix=True)
    lex.whitespace_split, lex.escape, lex.commenters = True, "", ""
    try:
        return list(lex)
    except ValueError as exc:
        raise ValueError(f"Could not read the custom arguments: {exc}") from exc


def build_args(entries: list[dict], layers: list[tuple[str, dict]], custom: str = "",
               context: Mapping[str, str] | None = None,
               facts: Mapping[str, Any] | None = None) -> tuple[list[str], list[str]]:
    """Returns (arguments, warnings). Model, port and mmproj are added by core/server.py."""
    context = {"mode": "single", **(context or {})}
    extra = split_custom(custom)
    typed = {part.split("=", 1)[0] for part in extra if part.startswith("-")}
    args, warnings = [], []
    for e in entries:
        value = resolve(e, layers, {})["value"]
        if value is None or not active(e, context):
            continue
        names = {e["flag"], e.get("off_flag"), *e.get("aliases", [])}
        if typed & names:
            warnings.append(f"{e['label']}: also in custom arguments, so the custom one is used")
            continue
        try:
            value = clean(e, value, facts)
        except ValueError as exc:
            warnings.append(f"{exc} (not sent)")
            continue
        if e.get("transform") == "vram_percent":
            from .gpu import total_mib
            value = max(0, round(total_mib() * (100 - int(value)) / 100))
        if e["type"] == "switch":
            args += [e["flag"]] if value else []
        elif e["type"] == "bool":
            args.append(e["flag"] if value else e["off_flag"])
        else:
            for flag in [e["flag"], *e.get("also", [])]:
                args += [flag, str(value)]
    return args + extra, warnings


def preview(command: list[str]) -> str:
    """The command as text for the screen or log, with secrets hidden."""
    shown, hide = [], False
    for part in command:
        name = part.split("=", 1)[0]
        if hide:
            shown.append("****")
        elif name in SECRET_FLAGS and "=" in part:
            shown.append(name + "=****")
        else:
            shown.append(part)
        hide = part in SECRET_FLAGS
    return subprocess.list2cmdline(shown)


def quoted(token: str) -> str:
    """The extra-arguments box has no escape character, so wrap in the other kind of quote."""
    if '"' in token:
        return f"'{token}'"
    return f'"{token}"' if re.search(r"[\s'{}]", token) else token
