"""The App object: settings, remembered load values, scan cache, model server, session token."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path
from typing import Any, Callable

from . import hf, paths, scanner
from .launch import Ports
from .model_config import ModelConfig
from . import llama_same
from .server import ModelServer
from .store import JsonStore
from .watchdog import Presence

SETTINGS_DEFAULTS = {"models_dir": "", "server_path": "", "llama_dir": "", "max_tokens": 4096, "starred": "", "ui_scale": 120, "look": {}, "list_collapsed": False, "hub_collapsed": False, "closed_groups": [], "long_task": False, "pinned": {}}


class App:
    def __init__(self, base: str | Path | None = None,
                 launcher: Callable[[], tuple[list[str], str | None]] | None = None) -> None:
        self.base = Path(base) if base else paths.BASE
        self.settings = JsonStore(self.base / "config" / "settings.json", SETTINGS_DEFAULTS)
        self.profiles = JsonStore(self.base / "config" / "profiles.json")
        self.model_config = ModelConfig(self.base / "config" / "model_settings.json")
        self.server = ModelServer(launcher or self._default_launcher, self.base / "logs" / "llama-server.log")
        self.ports = Ports()
        self.token = secrets.token_urlsafe(24)
        self.presence = Presence()
        self.proxy = None
        self.shutdown: Callable[[], None] = lambda: None  # main.py replaces this
        self.restart = False
        self._scan: dict[str, Any] | None = None
        self._scan_lock = threading.Lock()
        self.downloader = hf.Download()

    # --- locations (blank settings mean auto-detect) ---
    def models_dir(self) -> Path:
        value = str(self.settings.load().get("models_dir", "")).strip()
        return Path(value) if value else paths.default_models_dir(self.base)

    def server_path(self) -> str:
        value = str(self.settings.load().get("server_path", "")).strip()
        return value or llama_same.follows(self.base).get("exe") or paths.default_server_path(self.base)

    def _default_launcher(self) -> tuple[list[str], str | None]:
        exe = self.server_path()
        if not exe or not Path(exe).is_file():
            raise ValueError("llama-server was not found. Set its path in Settings.")
        return [exe], str(Path(exe).parent)

    # --- model scan (cached until refreshed) ---
    def get_scan(self, refresh: bool = False) -> dict[str, Any]:
        with self._scan_lock:
            if refresh or self._scan is None:
                self._scan = scanner.scan(self.models_dir())
            return self._scan

    def invalidate_scan(self) -> None:
        with self._scan_lock:
            self._scan = None

    def find_quant(self, key: str) -> tuple[dict, dict] | None:
        for model in self.get_scan()["models"]:
            for quant in model["quants"]:
                if quant["key"] == key:
                    return model, quant
        # Try matching by model id (no ::)
        for model in self.get_scan()["models"]:
            if model["id"] == key:
                return model, model["quants"][0]
        return None

    # --- last-used load values, per model+quant ---
    def last_loads(self) -> dict[str, Any]:
        return self.profiles.load()

    def remember_load(self, key: str, values: dict[str, Any]) -> None:
        self.profiles.update(**{key: values})
