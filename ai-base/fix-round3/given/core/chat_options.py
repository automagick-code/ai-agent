"""Chat options: system prompt files, tool flags, and the colours for llama-server's chat."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

TOOLS = [  # (id, label, risky)
    ("get_info", "Computer info", False), ("read_file", "Read files", False),
    ("file_glob_search", "Find files", False), ("grep_search", "Search inside files", False),
    ("write_file", "Write files", True), ("edit_file", "Edit files", True),
    ("exec_shell_command", "Run commands", True),
]
STYLE = Path(__file__).resolve().parent.parent / "static" / "style.css"
THEME = {  # llama.cpp chat colour name -> our colour name in the :root block of style.css
    "surface-page": "bg", "surface-muted": "panel2", "surface-raised": "panel", "surface-code": "bg",
    "surface-selected": "panel2", "fg-default": "text", "fg-muted": "muted", "line-default": "line",
    "line-field": "line", "action-primary": "accent", "fg-on-action": "accent-ink",
}


def theme_css(style: Path = STYLE) -> str:
    """Builds the built-in chat's colours from the app's own, so there is only one place to change them."""
    try:
        text = style.read_text(encoding="utf-8")
    except OSError:
        return ""
    root = re.search(r":root\s*\{(.*?)\}", re.sub(r"/\*.*?\*/", "", text, flags=re.S), re.S)
    ours = dict(re.findall(r"--([\w-]+)\s*:\s*([^;]+);", root[1])) if root else {}
    rules = ";".join(f"--{theirs}:{ours[name].strip()}" for theirs, name in THEME.items() if name in ours)
    return f".dark{{{rules}}}" if rules else ""


def _path(base: Path, key: str) -> Path:
    """key "" = the default prompt. Other keys are quant keys, which are not safe file names."""
    if not key:
        return base / "config" / "prompts" / "default.txt"
    if key == "llama":                      # one prompt for the llama.cpp chat, whatever the model
        return base / "config" / "prompts" / "llama.txt"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", key)[-60:]
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]
    return base / "config" / "prompts" / f"{safe}-{digest}.txt"


def read_prompt(base: Path, key: str) -> dict:
    """Returns {text, own, file}. own False means this model is using the default text."""
    path = _path(base, key)
    own = bool(key) and path.is_file()
    source = path if own or not key else _path(base, "")
    text = source.read_text(encoding="utf-8") if source.is_file() else ""
    return {"text": text, "own": own, "file": str(source)}


def save_prompt(base: Path, key: str, text: str) -> None:
    path = _path(base, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def use_default(base: Path, key: str) -> None:
    if key:
        _path(base, key).unlink(missing_ok=True)


def sync_ui_config(app) -> Path:
    """Writes the llama.cpp system prompt into the UI config file and points the Default template at it."""
    if not _path(app.base, "llama").is_file():
        save_prompt(app.base, "llama", read_prompt(app.base, "")["text"])
    path = app.base / "config" / "llama_ui.json"
    text = read_prompt(app.base, "llama")["text"]
    body = json.dumps({"systemMessage": text} if text.strip() else {}, indent=2)
    if not path.is_file() or path.read_text(encoding="utf-8") != body:
        path.write_text(body, encoding="utf-8")
    saved = app.model_config.get_value("app", "ui_config_file")
    if saved != str(path) and (not saved or Path(saved).name == path.name):
        app.model_config.set_value("app", "ui_config_file", str(path))
    return path


def tool_args(settings: dict) -> list[str]:
    """Launch flags. Tools are only switched on when the llama.cpp chat is the one in use."""
    if settings.get("chat_mode") != "llama":
        return []
    known = [t[0] for t in TOOLS]
    chosen = [t for t in settings.get("tools") or [] if t in known]
    args = ["--tools", ",".join(chosen)] if chosen else []
    mcp = str(settings.get("mcp_config") or "").strip()
    if mcp and Path(mcp).is_file():
        args += ["--mcp-servers-config", mcp]
    return args
