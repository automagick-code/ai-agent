"""Plans the FULL llama-server command once. The Terminal box and the play button both use plan(),
so what you see is exactly what runs (same model, mmproj, host, port, settings, custom arguments).
"""
from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

from .command import build_args, preview, split_custom
from .server import build_command, free_port


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


class Ports:
    """One port per quant, chosen when its command is first shown and reused when it loads."""

    def __init__(self) -> None:
        self._by_key: dict[str, int] = {}

    def planned(self, key: str) -> int:
        port = self._by_key.get(key)
        if port is None or not _port_free(port):
            port = self._by_key[key] = free_port()
        return port

    def take(self, key: str) -> int:
        """Used by Load. Forgets the port afterwards, so the next preview picks a fresh one."""
        port = self.planned(key)
        self._by_key.pop(key, None)
        return port


def _typed_port(args: list[str]) -> int | None:
    for i, a in enumerate(args):
        value = a.split("=", 1)[1] if a.startswith("--port=") else args[i + 1] if a == "--port" and i + 1 < len(args) else None
        if value is not None:
            try:
                return int(value)
            except ValueError:
                return None
    return None


def plan(app: Any, entries: list[dict], model: dict, quant: dict, custom: str | None = None,
         use_mmproj: bool = True, reserve_port: bool = False) -> dict[str, Any]:
    """Returns {command, parts, args, port, warnings}.

    args = everything after the model path (what ModelServer.start wants).
    parts = the command split in four, so the screen can colour it: base, settings, template, custom.
    """
    key = quant["key"]
    exact = app.model_config.get_value("exact", key)
    if exact:                              # Unsloth's command: nothing of ours is mixed in
        entries, custom, use_mmproj = [], exact, False
    if custom is None:
        custom = app.model_config.get_value("custom", key) or ""
    # Template args (saved for "_all" quant) apply to every model, before the quant's own custom.
    template = "" if exact else app.model_config.get_value("custom", "_all") or ""
    combined = (template + " " + custom).strip()
    args, warnings = build_args(entries, app.model_config.layers(key), custom=combined)
    model_path = quant["path"]
    if exact:
        args = split_custom(exact)
        for i, a in enumerate(args[:-1]):
            if a in ("-m", "--model"):
                model_path = args[i + 1] if Path(args[i + 1]).is_file() else model_path
                del args[i:i + 2]
                break
    n_combined = len(split_custom(combined))
    settings, typed = args[:len(args) - n_combined], args[len(args) - n_combined:]
    # Split typed into template and per-quant custom parts.
    n_template = len(split_custom(template)) if template else 0
    if n_template:
        template_args, custom_args = typed[:n_template], typed[n_template:]
    else:
        template_args, custom_args = [], typed
    lead = ["--mmproj", str(quant["mmproj"])] if use_mmproj and quant.get("mmproj") else []
    lead += ["--no-ui"]                    # this app is the only chat window
    if not {"-lv", "--verbosity", "--log-verbosity"} & set(args):
        lead += ["--log-verbosity", "4"]   # makes the log say what went to the graphics card
    all_args = lead + settings + typed
    port = _typed_port(all_args) or (app.ports.take(key) if reserve_port else app.ports.planned(key))
    try:
        prefix, _cwd = app.server.launcher()
    except ValueError:
        prefix = ["llama-server"]          # not found: still show the command, the state bar says why
    full = build_command(prefix, model_path, port, all_args)     # adds host/port unless typed
    base = full[:len(full) - len(all_args)] + lead
    return {"command": preview(full), "model": model_path, "exact": bool(exact), "args": all_args, "port": port, "warnings": warnings,
            "parts": {"base": preview(base), "settings": preview(settings), "template": preview(template_args),
                      "custom": preview(custom_args)}}
