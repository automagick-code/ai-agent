"""Tools the agent made itself. A recipe is a saved command with {blanks}; a script is a small Python file in config/tools.
Both run as an ordinary command, so every permission, the undo copies and the clear answer apply to them too."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from . import cards, checks
from .code.live import python_for

BLANK = re.compile(r"\{([a-z_]\w*)\}", re.I)
NAME = re.compile(r"[a-z][a-z0-9_]{2,39}")


def blanks(command: str) -> list[str]:
    return list(dict.fromkeys(BLANK.findall(command)))


def check_name(name: str, builtin) -> str:
    name = re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")        # never two _ in a row: that marks a tool of an MCP server
    if not name:
        raise ValueError("It has no name yet: send name too, short, with letters, numbers and _ (3 to 40).")
    if not NAME.fullmatch(name):
        raise ValueError("Give it a short name with letters, numbers and _ (3 to 40).")
    if name in builtin:
        raise ValueError(f"{name} is the name of a built-in tool. Choose another, or use op change to add to its card.")
    return name


def fill(card: dict, inputs: dict) -> str:
    """The command with its blanks filled in."""
    inputs = {str(k): v for k, v in (inputs or {}).items()}
    need = [b for b in blanks(card["command"]) if b not in inputs]
    if need:
        raise ValueError("Missing in inputs: " + ", ".join(f"{b} ({(card.get('inputs') or {}).get(b, '')})" for b in need))
    for name, value in inputs.items():
        if "\n" in str(value) or re.search(r"[;&|<>`]|\$\(", str(value)) and not card.get("raw"):
            raise ValueError(f"{name} may not hold ; & | < > or a line break: it is put into a command.")
    return BLANK.sub(lambda m: str(inputs[m[1]]), card["command"])


def home(base: Path) -> Path:
    return base / "config" / "tools"


def call(base: Path, card: dict, inputs: dict, folder) -> dict:
    """The run_command call that a recipe or script stands for."""
    if card.get("file"):
        known = card.get("inputs") or {}
        need = [k for k in known if k not in (inputs or {})]
        if need:
            raise ValueError("Missing in inputs: " + ", ".join(f"{k} ({known[k]})" for k in need))
        parts = [python_for(Path(folder)) if folder else python_for(base), str(home(base) / card["file"])]
        for k, v in (inputs or {}).items():
            parts += [f"--{k}", str(v)]
        command = subprocess.list2cmdline(parts)
    else:
        command = fill(card, inputs)
    use = card.get("with") or {}
    out = {"command": command, "cwd": use.get("cwd") or ""}
    if use.get("seconds"):
        out["seconds"] = int(float(use["seconds"]))
    if use.get("env"):
        out["env"] = use["env"]
    if use.get("path"):
        out["path"] = use["path"]
    return {k: v for k, v in out.items() if v not in ("", None)}


def write_script(base: Path, name: str, code: str) -> str:
    said = checks.fault(Path(f"{name}.py"), code)
    if said:
        raise ValueError(f"The script is not valid Python: {said}")
    folder = home(base)
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while (folder / f"{name}_{n}.py").exists():          # older versions stay, for Roll back
        n += 1
    (folder / f"{name}_{n}.py").write_text(code, encoding="utf-8")
    return f"{name}_{n}.py"


def line(row: dict) -> str:
    card, total = row["card"], cards.rate(row["name"])
    needs = ", ".join(f"{k} = {v}" if v else k for k, v in (card.get("inputs") or {}).items())
    return (f"{row['name']} [{row['kind']}]: {card.get('about', '')}" + (f" Inputs: {needs}." if needs else "")
            + (f" Worked {round(100 * (1 - total[1]))}% of the last {total[0]}." if total[0] else ""))


def listing(project_id) -> list[dict]:
    """All of them, also what is switched off (toolbox.state)."""
    return [r for r in cards.every(project_id) if r["kind"] in ("recipe", "script")]


def as_text(row: dict) -> str:
    return json.dumps({k: v for k, v in row["card"].items() if k != "chat"}, ensure_ascii=False, indent=1)
