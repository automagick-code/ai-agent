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


def parse(line: str, model_file: str) -> str | None:
    try:
        event = json.loads(line[line.index("{"):])["event"]
    except (ValueError, KeyError, TypeError):
        event = line
    if "Starting llama-server:" not in event or model_file.lower() not in event.lower():
        return None
    command = event.split("Starting llama-server:", 1)[1]
    command = re.sub(r"--chat-template-kwargs (\{.*?\})(?= --|$)",
                     lambda m: "--chat-template-kwargs '" + m[1] + "'", command.strip())
    tokens = shlex.split(command.replace("\\", "/"))[1:]
    kept, skipping = [], False
    for token in tokens:
        if re.match(r"-{1,2}[A-Za-z]", token):
            skipping = token in DROP
        if not skipping:
            kept.append(_quote(token))
    return " ".join(kept)


def last_args(model_path: str, root: Path = LOGS) -> str:
    name = Path(str(model_path).replace("\\", "/")).name
    files = sorted((p for p in root.rglob("*.log") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[:40]:
        with path.open("rb") as handle:
            handle.seek(max(path.stat().st_size - 4_000_000, 0))
            lines = handle.read().decode("utf-8", "replace").splitlines()
        for line in reversed(lines):
            found = parse(line, name)
            if found is not None:
                return found
    raise ValueError("Unsloth's logs have no launch of this model. Load it in Unsloth once, then try again.")
