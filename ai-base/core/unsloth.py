"""Copies the settings Unsloth used the last time it loaded a model (read from its logs)."""
from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

LOGS = Path.home() / ".unsloth"
# these belong to Unsloth, or this app already adds them
DROP = {"-m", "--model", "--port", "--host", "--alias", "--slot-save-path", "--api-key-file", "--api-key",
        "--mmproj", "--metrics", "--verbosity", "--no-ui"}


def _quote(token: str) -> str:
    """The extra-arguments box has no escape character, so wrap in the other kind of quote."""
    if '"' in token:
        return f"'{token}'"
    return f'"{token}"' if re.search(r"[\s'{}]", token) else token


# only what clashes with this app: its own port, address and keys
OWN = {"--port", "--host", "--alias", "--slot-save-path", "--api-key", "--api-key-file", "--path"}


def exact(model_path: str, root: Path = LOGS) -> str:
    """Unsloth's last launch of this model, word for word, minus the parts this app must own."""
    return last_args(model_path, root, OWN)


def parse(line: str, model_file: str, drop: set = DROP) -> str | None:
    try:
        event = json.loads(line[line.index("{"):])["event"]
    except (ValueError, KeyError, TypeError):
        event = line
    if "Starting llama-server:" not in event or model_file.lower() not in event.lower():
        return None
    command = event.split("Starting llama-server:", 1)[1]
    command = re.sub(r"--chat-template-kwargs (\{.*?\})(?= --|$)",
                     lambda m: "--chat-template-kwargs '" + m[1] + "'", command.strip())
    tokens = [t.replace("\x00", '"') for t in
              shlex.split(command.replace('\\"', "\x00").replace("\\", "/"))[1:]]
    kept, skipping = [], False
    for token in tokens:
        if re.match(r"-{1,2}[A-Za-z]", token):
            skipping = token in drop
        if not skipping:
            kept.append(_quote(token))
    return " ".join(kept)


def last_tokens(model_path: str, root: Path = LOGS) -> list[str]:
    return shlex.split(last_args(model_path, root))


FLAG = re.compile(r"-{1,2}[A-Za-z]")
# things llama-server already does by default, or that only matter for Unsloth's own screens
IGNORE = {"--jinja", "--no-context-shift", "--parallel", "-np", "--video-fps", "--video-timestamp-interval",
          "--ctx-checkpoints", "--spec-draft-sampling"}


def to_settings(tokens: list[str], entries: list[dict], total_mib: int) -> dict:
    """Turns Unsloth's arguments into this app's settings. Defaults are left out; unknown ones go to the extra box."""
    from .resolve import clean
    by = {}
    for e in entries:
        for flag in [e["flag"], e.get("off_flag"), *e.get("aliases", []), *e.get("also", [])]:
            if flag:
                by[flag] = e
    applied, custom, skipped, seen = [], [], [], set()
    i = 0
    while i < len(tokens):
        flag = tokens[i]
        i += 1
        value = None
        if i < len(tokens) and not FLAG.match(tokens[i]):
            value, i = tokens[i], i + 1
        if flag in IGNORE:
            skipped.append(flag)
            continue
        entry = by.get(flag)
        if flag == "--fit-target" and value and value.isdigit():
            entry, value = by.get("--fit-percent") or next((e for e in entries if e["id"] == "fit_percent"), None), None
            if entry:
                value = str(max(50, min(100, round(100 - int(tokens[i - 1]) * 100 / total_mib))))
        if not entry:
            custom += [flag] + ([_quote(value)] if value is not None else [])
            continue
        if entry["type"] in ("switch", "bool"):
            value = flag != entry.get("off_flag")
        try:
            value = clean(entry, value)
        except ValueError:
            custom += [flag] + ([_quote(str(value))] if value is not None else [])
            continue
        default = str(entry.get("default_text", "")).split(" ")[0].lower()
        same = (value is True and default == "on") or (value is False and default == "off") or str(value).lower() == default
        if same or entry["id"] in seen:
            skipped.append(flag)
            continue
        seen.add(entry["id"])
        applied.append((entry["id"], entry["label"], value))
    return {"applied": applied, "custom": " ".join(custom), "skipped": skipped}
def last_args(model_path: str, root: Path = LOGS, drop: set = DROP) -> str:
    name = Path(str(model_path).replace("\\", "/")).name
    files = sorted((p for p in root.rglob("*.log") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[:40]:
        with path.open("rb") as handle:
            handle.seek(max(path.stat().st_size - 4_000_000, 0))
            lines = handle.read().decode("utf-8", "replace").splitlines()
        for line in reversed(lines):
            found = parse(line, name, drop)
            if found is not None:
                return found
    raise ValueError("Unsloth's logs have no launch of this model. Load it in Unsloth once, then try again.")
