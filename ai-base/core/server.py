"""Starts, watches and stops one llama-server process.

The launch flags live in FLAGS and build_command() only, so the future settings catalog can
replace them without touching the rest of the app.
"""
from __future__ import annotations

import atexit
import os
import shlex
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable
from . import command

FLAGS = {"model": "--model", "host": "--host", "port": "--port", "ctx_size": "--ctx-size",
         "gpu_layers": "--gpu-layers", "mmproj": "--mmproj"}


def build_command(prefix, model_path, port, layers, mmproj=None, args=None):
    """Build llama-server command. Base flags added only if not already in *args*."""
    cmd = list(prefix) + [FLAGS["model"], str(model_path)]
    if mmproj:
        cmd += [FLAGS["mmproj"], str(mmproj)]
    args = list(args or [])
    typed = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    ctx_val, ngl_val = None, None
    for _name, values in layers:
        if "ctx_size" in values and ctx_val is None:
            ctx_val = values["ctx_size"]
        if "gpu_layers" in values and ngl_val is None:
            ngl_val = values["gpu_layers"]
    if "--ctx-size" not in typed and ctx_val is not None:
        cmd += [FLAGS["ctx_size"], str(ctx_val)]
    if "--gpu-layers" not in typed and ngl_val is not None:
        cmd += [FLAGS["gpu_layers"], str(ngl_val)]
    if "--host" not in typed:
        cmd += [FLAGS["host"], "127.0.0.1"]
    if "--port" not in typed:
        cmd += [FLAGS["port"], str(port)]
    return cmd + args


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class ModelServer:
    """launcher() returns (command_prefix, working_dir) and raises ValueError if llama-server is missing."""

    def __init__(self, launcher: Callable[[], tuple[list[str], str | None]], log_path: str | Path,
                 ready_timeout: float = 180) -> None:
        self.launcher, self.log_path, self.ready_timeout = launcher, Path(log_path), ready_timeout
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._log = None
        self._gen = 0
        self._s: dict[str, Any] = self._blank()
        atexit.register(self.stop)

    @staticmethod
    def _blank():
        return {"state": "idle", "message": "No model loaded", "error": "", "key": None,
                "label": None, "port": None, "pid": None, "ctx": None, "gpu_layers": None}

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None and self._s["state"] in ("ready", "starting"):
                message = ("llama-server exited before the model was ready" if self._s["state"] == "starting"
                           else "llama-server stopped unexpectedly")
                self._s.update(state="error", message=message, error=self.tail_log())
            return dict(self._s, pid=self._proc.pid if self._proc and self._proc.poll() is None else None)

    def tail_log(self, lines: int = 12) -> str:
        try:
            return "\n".join(self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return ""

    def start(self, model_path, layers=None, mmproj=None, custom_args="",
              key=None, label=None, args=None):
        """Start llama-server. *layers* is [(name, {setting_id: value}), ...]."""
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                raise ValueError("A model is already running. Stop it first.")
            if not Path(model_path).is_file():
                raise ValueError(f"Model file not found: {model_path}")
            prefix, cwd = self.launcher()
            extra = shlex.split(custom_args, posix=(os.name != "nt")) if custom_args.strip() else []
            final_args = list(args) if args else extra
            port = free_port()
            cmd = build_command(prefix, model_path, port, layers, mmproj, final_args)
            # Use caller's --port if present
            for i, a in enumerate(final_args):
                if a == "--port" and i + 1 < len(final_args):
                    try:
                        port = int(final_args[i + 1])
                    except ValueError:
                        pass
                    break
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._close_log()
            self._log = self.log_path.open("wb", buffering=0)
            self._log.write(("# " + command.preview(cmd) + "\n").encode("utf-8", "replace"))
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            try:
                self._proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=self._log,
                                              stderr=subprocess.STDOUT, creationflags=flags)
            except OSError as exc:
                self._proc = None
                self._close_log()
                self._s = dict(self._blank(), state="error", message="Could not start llama-server", error=str(exc))
                raise ValueError(str(exc)) from exc
            # Extract ctx/gpu_layers from layers for status display
            ctx_val, ngl_val = None, None
            for _name, values in (layers or []):
                if "ctx_size" in values and ctx_val is None:
                    ctx_val = values["ctx_size"]
                if "gpu_layers" in values and ngl_val is None:
                    ngl_val = values["gpu_layers"]
            self._gen += 1
            self._s = dict(self._blank(), state="starting",
                           message=f"Loading {label or Path(model_path).name}…",
                           key=key, label=label, port=port, ctx=ctx_val, gpu_layers=ngl_val)
            threading.Thread(target=self._wait_ready, args=(self._gen, self._proc, port), daemon=True).start()

    def _wait_ready(self, gen: int, proc: subprocess.Popen, port: int) -> None:
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            with self._lock:
                if gen != self._gen:
                    return
            if proc.poll() is not None:
                self._fail(gen, "llama-server exited before the model was ready")
                return
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        with self._lock:
                            if gen == self._gen:
                                self._s.update(state="ready", message=f"{self._s['label']} is ready")
                        return
            except OSError:
                pass
            time.sleep(0.3)
        self._fail(gen, "Model startup timed out")

    def _fail(self, gen: int, message: str) -> None:
        with self._lock:
            if gen == self._gen:
                self._s.update(state="error", message=message, error=self.tail_log())

    def stop(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
            self._gen += 1
            self._s = self._blank()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        with self._lock:
            self._close_log()

    def _close_log(self) -> None:
        if self._log is not None:
            try:
                self._log.close()
            finally:
                self._log = None
