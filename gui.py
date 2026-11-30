"""Local windowed launcher for llama.cpp."""

from __future__ import annotations

import atexit
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resource_report import ReportError, build_report
from model_profiles import ModelProfileStore
from server_capabilities import ServerCapabilityStore, option_override_arguments, validate_option_overrides
from hub_download import HubDownloader, HubDownloadAPI, HubDownloadError


MODELS_DIR = ROOT / "Models"
CONFIG_PATH = ROOT / "config" / "config.json"
SETTINGS_PATH = ROOT / "config" / "ui_settings.json"
LOG_DIR = ROOT / "logs"
LOG_PATH = LOG_DIR / "llama-server.log"
MODEL_PROFILE_CACHE_PATH = ROOT / "config" / "model_profiles.json"
SERVER_CAPABILITY_CACHE_PATH = ROOT / "config" / "server_capabilities.json"
DEFAULT_SERVER_OPTIONS = {"--reasoning": "on", "--reasoning-format": "deepseek"}


# The app shell (HTML/CSS/JS) used to live inlined as a single PAGE string.
# It is now split into static/index.html, static/style.css, and static/app.js
# and served from /static/. See docs/tasks/2026-11-28-split-inlined-page.md.



def load_project_config() -> dict[str, Any]:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def find_server() -> str:
    candidates: list[Path] = []
    for relative in ("runtime/llama.cpp/llama-server.exe", "runtime/llama-server.exe", "llama.cpp/llama-server.exe", "llama-server.exe"):
        candidates.append(ROOT / relative)
    path_hit = shutil.which("llama-server.exe") or shutil.which("llama-server")
    if path_hit:
        candidates.append(Path(path_hit))
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates.extend([
        local / "Programs" / "Ollama" / "lib" / "ollama" / "llama-server.exe",
        program_files / "Ollama" / "lib" / "ollama" / "llama-server.exe",
    ])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.resolve())
    return ""


def list_models(directory: str | Path) -> list[dict[str, Any]]:
    folder = Path(directory).expanduser()
    if not folder.is_dir():
        return []
    result = []
    try:
        paths = sorted(folder.glob("*.gguf"), key=lambda item: item.name.casefold())
    except OSError:
        return []
    for path in paths:
        try:
            result.append({"name": path.name, "size_gb": round(path.stat().st_size / (1024**3), 2)})
        except OSError:
            continue
    return result


def build_server_command(
    server_path: str | Path,
    model_path: str | Path,
    port: int | str,
    context_size: int,
    gpu_layers: int | str,
    max_tokens: int,
    server_options: dict[str, Any],
    capabilities: dict[str, Any],
) -> list[str]:
    command = [
        str(server_path), "--model", str(model_path),
        "--host", "127.0.0.1", "--port", str(port),
        "--ctx-size", str(context_size), "--gpu-layers", str(gpu_layers),
        "--n-predict", str(max_tokens),
    ]
    command.extend(option_override_arguments(capabilities.get("options", []), server_options))
    return command


def defaults() -> dict[str, Any]:
    project = load_project_config()
    app = project.get("APP", {})
    model_dir = Path(str(app.get("model_dir", "Models"))).expanduser()
    if not model_dir.is_absolute():
        model_dir = ROOT / model_dir
    model_dir = model_dir.resolve()
    models = list_models(model_dir)
    desired = Path(str(app.get("default_model", ""))).name.casefold()
    model = next((entry["name"] for entry in models if entry["name"].casefold() == desired), "")
    if not model:
        model = next((entry["name"] for entry in models if entry["name"].casefold() == "qwen3.5-9b-q4_k_m.gguf"), "")
    if not model and models:
        model = models[0]["name"]
    configured_server = Path(str(app.get("server_path", "runtime/llama.cpp/llama-server.exe"))).expanduser()
    if not configured_server.is_absolute():
        configured_server = ROOT / configured_server
    server_path = str(configured_server.resolve()) if configured_server.is_file() else find_server()
    return {
        "model_dir": str(model_dir),
        "selected_model": model,
        "server_path": server_path,
        "context_size": int(app.get("context_size", 4096)),
        "gpu_layers": int(app.get("gpu_layers", 99)),
        "max_tokens": int(app.get("max_tokens", 4096)),
        "server_options": {},
    }


class LocalRuntime:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.model_profiles = ModelProfileStore(MODEL_PROFILE_CACHE_PATH)
        self.server_capabilities = ServerCapabilityStore(SERVER_CAPABILITY_CACHE_PATH)
        self.settings = defaults()
        try:
            saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                self.settings.update(saved)
        except (OSError, json.JSONDecodeError):
            pass
        saved_options = self.settings.get("server_options", {})
        if not isinstance(saved_options, dict):
            saved_options = {}
        capabilities = self.get_server_capabilities(self.settings.get("server_path", ""))
        available_flags = {option.get("canonical_flag") for option in capabilities.get("options", [])}
        defaults_for_runtime = {flag: value for flag, value in DEFAULT_SERVER_OPTIONS.items() if flag in available_flags}
        self.settings["server_options"] = {**defaults_for_runtime, **saved_options}
        self.settings.pop("enable_thinking", None)
        self.settings["models"] = self.discover_models(self.settings["model_dir"])
        if not any(m["name"] == self.settings.get("selected_model") for m in self.settings["models"]):
            self.settings["selected_model"] = self.settings["models"][0]["name"] if self.settings["models"] else ""
        self.process: subprocess.Popen[bytes] | None = None
        self.log_file = None
        self.port: int | None = None
        self.status = "idle"
        self.message = "Ready to start a local model"
        self.error = ""

    def discover_models(self, directory: str | Path) -> list[dict[str, Any]]:
        folder = Path(directory).expanduser()
        try:
            paths = sorted(folder.rglob("*.gguf"), key=lambda item: item.name.casefold()) if folder.is_dir() else []
        except OSError:
            paths = []
        models = self.model_profiles.discover(paths)
        try:
            if folder.resolve() == Path(self.settings["model_dir"]).resolve():
                self.settings["models"] = models
        except (OSError, KeyError):
            pass
        return models

    def get_model_profile(self, directory: str | Path, name: str) -> dict[str, Any] | None:
        folder = Path(directory).expanduser()
        if not name or Path(name).name != name or not name.casefold().endswith(".gguf"):
            return None
        path = folder / name
        if not path.is_file():
            return None
        return self.model_profiles.get(path)

    def get_server_capabilities(self, executable: str | Path | None = None, force: bool = False) -> dict[str, Any]:
        return self.server_capabilities.inspect(executable or self.settings.get("server_path", ""), force=force)

    def preview_command(self, data: dict[str, Any]) -> dict[str, Any]:
        model_dir = Path(str(data.get("model_dir", self.settings["model_dir"]))).expanduser().resolve()
        model_name = str(data.get("selected_model", self.settings["selected_model"]))
        if not model_name or Path(model_name).name != model_name:
            raise ValueError("Choose a model from the configured model folder.")
        model_path = model_dir / model_name
        if not model_path.is_file():
            raise ValueError("The selected GGUF model was not found in the configured folder.")
        server_path = Path(str(data.get("server_path", self.settings["server_path"]))).expanduser().resolve()
        if not server_path.is_file():
            raise ValueError("The configured llama-server executable was not found.")
        try:
            context_size = int(data.get("context_size", self.settings["context_size"]))
            gpu_layers = int(data.get("gpu_layers", self.settings["gpu_layers"]))
            max_tokens = int(data.get("max_tokens", self.settings["max_tokens"]))
        except (TypeError, ValueError) as exc:
            raise ValueError("Context, GPU layers, and response tokens must be whole numbers.") from exc
        if not 512 <= context_size <= 131072 or not 0 <= gpu_layers <= 999 or not 1 <= max_tokens <= 32768:
            raise ValueError("One or more basic model/server settings are outside their allowed range.")
        capabilities = self.get_server_capabilities(server_path)
        overrides = validate_option_overrides(capabilities.get("options", []), data.get("server_options", {}))
        command = build_server_command(server_path, model_path, "<dynamic-port>", context_size, gpu_layers, max_tokens, overrides, capabilities)
        return {"argv": command, "command": subprocess.list2cmdline(command), "server_options": overrides}

    def state(self) -> dict[str, Any]:
        with self.lock:
            running = self.process is not None and self.process.poll() is None
            if self.process is not None and not running and self.status in ("ready", "starting"):
                self.status = "error"
                self.message = "The local llama.cpp server stopped"
                self.error = self.tail_log()
            value = dict(self.settings)
            value.update({
                "status": self.status,
                "message": self.message,
                "error": self.error,
                "process_running": running,
                "chat_ready": bool(running and self.status == "ready"),
                "server_address": f"127.0.0.1:{self.port}" if self.port else "Not connected",
                "server_pid": self.process.pid if running and self.process else None,
                "log_path": str(LOG_PATH),
            })
            return value

    def tail_log(self) -> str:
        try:
            return "\n".join(LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
        except OSError:
            return ""

    def save_settings(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            model_dir = Path(str(data.get("model_dir", "")).strip().strip('"')).expanduser()
            if not model_dir.is_dir():
                raise ValueError("That model folder does not exist. Choose a folder containing your .gguf models.")
            model_dir = model_dir.resolve()
            models = self.discover_models(model_dir)
            if not models:
                raise ValueError("No .gguf model files were found in that folder.")
            selected_model = str(data.get("selected_model", ""))
            if not any(item["name"] == selected_model for item in models):
                raise ValueError("Select a model from the model folder.")
            server_path = Path(str(data.get("server_path", "")).strip().strip('"')).expanduser()
            if not server_path.is_file():
                raise ValueError("The llama-server executable was not found. Check its full path.")
            server_path = server_path.resolve()
            try:
                context_size = int(data.get("context_size", 4096))
                gpu_layers = int(data.get("gpu_layers", 99))
                max_tokens = int(data.get("max_tokens", 4096))
            except (TypeError, ValueError) as exc:
                raise ValueError("Enter whole numbers for context, GPU layers, and response tokens.") from exc
            if not 512 <= context_size <= 131072:
                raise ValueError("Context size must be between 512 and 131072.")
            if not 0 <= gpu_layers <= 999:
                raise ValueError("CUDA GPU layers must be between 0 and 999.")
            if not 1 <= max_tokens <= 32768:
                raise ValueError("Maximum response tokens must be between 1 and 32768.")
            capabilities = self.get_server_capabilities(server_path)
            server_options = validate_option_overrides(capabilities.get("options", []), data.get("server_options", self.settings.get("server_options", {})))

            self.settings.update({
                "model_dir": str(model_dir),
                "selected_model": selected_model,
                "server_path": str(server_path),
                "context_size": context_size,
                "gpu_layers": gpu_layers,
                "max_tokens": max_tokens,
                "server_options": server_options,
                "models": models,
            })
            self._persist_settings()
            return self.state()

    def _persist_settings(self) -> None:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        stored = {key: value for key, value in self.settings.items() if key not in ("models", "enable_thinking")}
        temp = SETTINGS_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(stored, indent=2), encoding="utf-8")
        temp.replace(SETTINGS_PATH)

    def start(self, request: dict[str, Any]) -> None:
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                raise ValueError("A local model server is already running. Stop it before starting another model.")
            selected_name = str(request.get("model", self.settings["selected_model"]))
            model_path = next((Path(self.settings["model_dir"]) / item["name"] for item in self.settings["models"] if item["name"] == selected_name), None)
            if model_path is None or not model_path.is_file():
                raise ValueError("Choose a GGUF model from the configured model folder.")
            server_path = Path(self.settings["server_path"])
            if not server_path.is_file():
                raise ValueError("The configured llama-server executable no longer exists. Update it in Settings.")

            self.settings["selected_model"] = selected_name
            self._persist_settings()
            self.port = self._free_port()
            self.status = "starting"
            self.message = f"Loading {selected_name}…"
            self.error = ""
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            self.log_file = LOG_PATH.open("ab", buffering=0)
            capabilities = self.get_server_capabilities(server_path)
            server_options = validate_option_overrides(capabilities.get("options", []), self.settings.get("server_options", {}))
            command = build_server_command(
                server_path, model_path.resolve(), self.port,
                self.settings["context_size"], self.settings["gpu_layers"],
                self.settings["max_tokens"], server_options, capabilities,
            )
            startupinfo = None
            creationflags = 0
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0
                creationflags = subprocess.CREATE_NO_WINDOW
            try:
                self.process = subprocess.Popen(
                    command,
                    cwd=str(server_path.parent),
                    stdin=subprocess.DEVNULL,
                    stdout=self.log_file,
                    stderr=subprocess.STDOUT,
                    startupinfo=startupinfo,
                    creationflags=creationflags,
                )
            except OSError as exc:
                self.process = None
                self.status = "error"
                self.message = "Could not start llama-server"
                self.error = str(exc)
                self.close_log()
                raise ValueError(str(exc)) from exc
            threading.Thread(target=self._wait_until_ready, daemon=True).start()

    @staticmethod
    def _free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _wait_until_ready(self) -> None:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            with self.lock:
                process, port = self.process, self.port
                if process is None:
                    return
                if process.poll() is not None:
                    self.status = "error"
                    self.message = "llama-server exited before the model was ready"
                    self.error = self.tail_log()
                    self.close_log()
                    return
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                    if response.status == 200:
                        with self.lock:
                            if self.process is process and process.poll() is None:
                                self.status = "ready"
                                self.message = f"{self.settings['selected_model']} is ready"
                        return
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                self.status = "error"
                self.message = "Model startup timed out"
                self.error = self.tail_log()

    def stop(self) -> None:
        with self.lock:
            process = self.process
            if process is None:
                self.status = "idle"
                self.message = "Ready to start a local model"
                return
            self.status = "stopping"
            self.message = "Stopping the local model…"
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        with self.lock:
            self.process = None
            self.port = None
            self.status = "idle"
            self.message = "Ready to start a local model"
            self.error = ""
            self.close_log()

    def _chat_request(self, messages: Any, effort: str) -> urllib.request.Request:
        if not isinstance(messages, list) or not messages:
            raise ValueError("Send a message before requesting a response.")
        if len(messages) > 80:
            raise ValueError("This conversation is too long to send at once. Start a new chat or shorten it.")
        clean_messages = []
        for item in messages:
            if not isinstance(item, dict) or item.get("role") not in ("user", "assistant", "system"):
                raise ValueError("The conversation contains an invalid message.")
            content = item.get("content")
            if not isinstance(content, str) or len(content) > 200_000:
                raise ValueError("A message is empty or too long.")
            clean_message = {"role": item["role"], "content": content}
            reasoning = item.get("reasoning_content")
            if item["role"] == "assistant" and isinstance(reasoning, str) and reasoning:
                if len(reasoning) > 200_000:
                    raise ValueError("A reasoning message is too long.")
                clean_message["reasoning_content"] = reasoning
            clean_messages.append(clean_message)
        with self.lock:
            if self.status != "ready" or self.port is None:
                raise ValueError("The local model is not ready yet.")
            port = self.port
            max_tokens = self.settings["max_tokens"]
        budgets = {"off": 0, "low": 256, "medium": 1024, "high": 2048}
        if effort not in budgets:
            raise ValueError("Choose Off, Low, Medium, or High effort.")
        body: dict[str, Any] = {
            "messages": clean_messages,
            "max_tokens": max_tokens,
            "thinking_budget_tokens": budgets[effort],
            "stream": True,
        }
        if effort != "off":
            body["reasoning_effort"] = effort
        return urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

    def stream_chat(self, messages: Any, effort: str):
        req = self._chat_request(messages, effort)
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choice = (chunk.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    reasoning = delta.get("reasoning_content")
                    content = delta.get("content")
                    if isinstance(reasoning, str) and reasoning:
                        yield {"type": "reasoning", "text": reasoning}
                    if isinstance(content, str) and content:
                        yield {"type": "content", "text": content}
                    if choice.get("finish_reason"):
                        yield {"type": "finish", "reason": choice["finish_reason"]}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[-1200:]
            raise ValueError(f"llama-server returned HTTP {exc.code}: {detail}") from exc
        except (OSError, urllib.error.URLError) as exc:
            raise ValueError(f"Could not reach the local model server: {exc}") from exc

    def diagnostics(self) -> dict[str, Any]:
        state = self.state()
        result = {
            "status": state["status"],
            "address": state["server_address"],
            "pid": state["server_pid"],
            "server_path": state["server_path"],
            "model": state["selected_model"],
            "log_path": state["log_path"],
            "health": "not running",
            "log_tail": self.tail_log(),
        }
        if state["process_running"] and self.port:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=3) as response:
                    result["health"] = "healthy" if response.status == 200 else f"HTTP {response.status}"
            except (OSError, urllib.error.URLError) as exc:
                result["health"] = f"unreachable: {exc}"
        return result

    def select_model(self, model_name: str) -> None:
        with self.lock:
            if not any(item["name"] == model_name for item in self.settings["models"]):
                raise ValueError("Choose a model from the configured model folder.")
            self.settings["selected_model"] = model_name
            self._persist_settings()
            self.status = "starting"
            self.message = f"Restarting with {model_name}…"
        threading.Thread(target=self._restart_selected_model, daemon=True).start()

    def _restart_selected_model(self) -> None:
        try:
            self.stop()
            self.start({})
        except (ValueError, OSError) as exc:
            with self.lock:
                self.status = "error"
                self.message = "Could not restart the selected model"
                self.error = str(exc) + "\n" + self.tail_log()

    def close_log(self) -> None:
        if self.log_file is not None:
            self.log_file.close()
            self.log_file = None


RUNTIME = LocalRuntime()
atexit.register(RUNTIME.stop)


# The Hub downloader fetches models from Hugging Face and copies the GGUF into
# the local model folder. It is separate from RUNTIME (the llama.cpp server).
HUB_DOWNLOADER = HubDownloader(MODELS_DIR, ROOT / "hub_cache")
HUB_API = HubDownloadAPI(HUB_DOWNLOADER)


def edge_or_chrome() -> Path | None:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        local / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        local / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for exe in ("msedge.exe", "chrome.exe"):
        found = shutil.which(exe)
        if found:
            candidates.append(Path(found))
    if os.name == "nt":
        try:
            import winreg

            for exe in ("msedge.exe", "chrome.exe"):
                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    key_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
                    try:
                        with winreg.OpenKey(hive, key_path) as key:
                            registered, _ = winreg.QueryValueEx(key, "")
                        candidates.append(Path(registered))
                    except OSError:
                        pass
        except ImportError:
            pass
    return next((path for path in candidates if path.is_file()), None)


def open_app_window(url: str) -> None:
    browser = edge_or_chrome()
    if browser is None:
        webbrowser.open(url, new=1)
        return
    kwargs: dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    subprocess.Popen([str(browser), f"--app={url}"], **kwargs)


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalAIAgent/1.1"

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def send_json(self, status: int, value: dict[str, Any]) -> None:
        payload = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_000_000:
            raise ValueError("Request is too large.")
        try:
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Invalid JSON request.") from exc
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    @staticmethod
    def _content_type_for(name: str) -> str:
        if name.endswith(".css"):
            return "text/css; charset=utf-8"
        if name.endswith(".js"):
            return "application/javascript; charset=utf-8"
        if name.endswith(".html"):
            return "text/html; charset=utf-8"
        return "application/octet-stream"

    def serve_index(self) -> None:
        page = (ROOT / "static" / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def serve_static(self, relative: str) -> None:
        static_dir = (ROOT / "static").resolve()
        path = (static_dir / relative).resolve()
        if path != static_dir and not path.is_relative_to(static_dir):
            self.send_json(404, {"error": "Not found."})
            return
        if not path.is_file():
            self.send_json(404, {"error": "Not found."})
            return
        page = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", self._content_type_for(relative))
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.serve_index()
        elif parsed.path.startswith("/static/"):
            self.serve_static(parsed.path[len("/static/"):])
        elif parsed.path == "/api/state":
            self.send_json(200, RUNTIME.state())
        elif parsed.path == "/api/diagnostics":
            self.send_json(200, RUNTIME.diagnostics())
        elif parsed.path == "/api/model-profile":
            query = parse_qs(parsed.query)
            directory = query.get("model_dir", [RUNTIME.settings.get("model_dir", str(MODELS_DIR))])[0]
            name = query.get("name", [""])[0]
            profile = RUNTIME.get_model_profile(directory, name)
            if profile is None:
                self.send_json(404, {"error": "No cached profile was found for that model."})
            else:
                self.send_json(200, profile)
        elif parsed.path == "/api/server-options":
            query = parse_qs(parsed.query)
            executable = query.get("server_path", [RUNTIME.settings.get("server_path", "")])[0]
            force = query.get("refresh", ["0"])[0] == "1"
            self.send_json(200, RUNTIME.get_server_capabilities(executable, force=force))
        elif parsed.path == "/api/resource-report":
            try:
                query = parse_qs(parsed.query)
                goal = query.get("goal", ["fit_headroom"])[0]
                reserve_percent = int(query.get("reserve_percent", ["20"])[0])
                self.send_json(200, build_report(goal, reserve_percent))
            except (ReportError, ValueError) as exc:
                self.send_json(400, {"error": str(exc)})
        elif parsed.path == "/api/hub-search":
            query = parse_qs(parsed.query)
            term = query.get("q", [""])[0]
            limit = int(query.get("limit", ["25"])[0])
            try:
                self.send_json(200, {"results": HUB_API.downloader.search(term, limit=limit)})
            except HubDownloadError as exc:
                self.send_json(400, {"error": str(exc)})
        elif parsed.path == "/api/hub-info":
            query = parse_qs(parsed.query)
            repo_id = query.get("repo_id", [""])[0]
            try:
                self.send_json(200, HUB_API.downloader.model_info(repo_id))
            except HubDownloadError as exc:
                self.send_json(400, {"error": str(exc)})
        elif parsed.path == "/api/hub-progress":
            query = parse_qs(parsed.query)
            channel = query.get("channel", [""])[0]
            self.send_json(200, HUB_API.poll(channel))
        elif parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self.send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            if self.path == "/api/command-preview":
                self.send_json(200, RUNTIME.preview_command(self.read_json()))
            elif self.path == "/api/settings":
                state = RUNTIME.save_settings(self.read_json())
                self.send_json(200, {"state": state})
            elif self.path == "/api/scan-models":
                request = self.read_json()
                folder = Path(str(request.get("model_dir", "")).strip().strip('"')).expanduser()
                if not folder.is_dir():
                    raise ValueError("That model folder does not exist.")
                self.send_json(200, {"models": RUNTIME.discover_models(folder.resolve())})
            elif self.path == "/api/hub-download":
                request = self.read_json()
                repo_id = str(request.get("repo_id", "")).strip()
                quant = str(request.get("quant", "")).strip() or None
                revision = str(request.get("revision", "")).strip() or None
                try:
                    channel = HUB_API.run_download(repo_id, quant, revision)
                except HubDownloadError as exc:
                    self.send_json(400, {"error": str(exc)})
                else:
                    self.send_json(200, {"channel": channel["channel"]})
            elif self.path == "/api/start":
                RUNTIME.start(self.read_json())
                self.send_json(202, {"status": "starting"})
            elif self.path == "/api/model":
                request = self.read_json()
                RUNTIME.select_model(str(request.get("model", "")))
                self.send_json(202, {"status": "restarting"})
            elif self.path == "/api/chat":
                request = self.read_json()
                events = RUNTIME.stream_chat(request.get("messages"), str(request.get("effort", "low")))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, no-transform")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try:
                    for event in events:
                        self.wfile.write(f"data: {json.dumps(event)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                except (ValueError, OSError) as exc:
                    try:
                        self.wfile.write(f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    except OSError:
                        pass
            elif self.path == "/api/stop":
                threading.Thread(target=RUNTIME.stop, daemon=True).start()
                self.send_json(202, {"status": "stopping"})
            elif self.path == "/api/quit":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                self.send_json(202, {"status": "closing"})
            elif self.path == "/api/window-closed":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                self.send_response(204)
                self.end_headers()
            else:
                self.send_json(404, {"error": "Not found"})
        except (ValueError, TypeError, OSError) as exc:
            self.send_json(400, {"error": str(exc)})


def launch_app() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    host, port = server.server_address
    threading.Timer(0.5, lambda: open_app_window(f"http://{host}:{port}/")).start()
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        RUNTIME.stop()
        server.server_close()


if __name__ == "__main__":
    launch_app()
