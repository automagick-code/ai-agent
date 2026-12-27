"""The model at work in a test: what it is told, the tools it gets, one turn of it, and one call of a file tool. The loop around it is tasks/stack_try.py."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from core import agent_tools
from core.policy import NotRun

NAMES = ("list_folder", "read_file", "write_file", "edit_file", "delete")
HIDE = {"why"}                                        # belongs to the app's gates; here everything is answered yes or no
SYSTEM = "You are a coding assistant on the user's Windows PC. You work in the folder {root} and nowhere else. Do what the user asks, using your tools. When you are finished, tell the user in a few plain sentences what you did or found."
ASK = "If the request is unclear, can be meant in more than one way, or does not fit what you find in the files, do not guess and do not go on thinking about it: ask the user one short question and stop there. If it is clear, just do it."      # his idea of 12-24 11:17


class OutOfTime(Exception):
    pass


class Stopped(Exception):
    """Stop was pressed. What there is so far is kept."""


def house() -> list[str]:
    """What everybody who runs a command here must know about this PC."""
    out = ["Commands run in Windows PowerShell 5: no bash (no &&, no for f in, no printf, no diff FILE FILE); python is on the PATH. A Python file starts another program with subprocess.run([shutil.which(NAME), ...]): by the bare name Windows does not find a .cmd. "
           "Out-File, Set-Content and > put a mark at the start of a text file or write it as UTF-16: text files are made with \"write a file\" or with Python."] if os.name == "nt" else []
    if any(Path(sys.executable).parent.glob("python*._pth")):       # the portable Python that comes with the app
        out.append("The python here does not look in the current folder nor in the script's own folder for imports. Tests are started in the project's own folder: python -m unittest discover -s FOLDER_OF_THE_TESTS. "
                   "python -c and scripts that import files of the project begin with: import sys; sys.path.insert(0, '.')")
    return out


def specs() -> list[dict]:
    """The app's own file tools, without the parts that belong to its gates."""
    out = []
    for _action, spec in agent_tools.SPECS:
        f = spec["function"]
        if f["name"] in NAMES:
            props = {k: v for k, v in f["parameters"]["properties"].items() if k not in HIDE}
            out.append({"type": "function", "function": {"name": f["name"], "description": f["description"].replace(agent_tools.WHY, "").strip(), "parameters": {"type": "object", "required": f["parameters"]["required"], "properties": props}}})
    return out


def answer(port: int, messages: list, tools: list, end: float, stop, think: int = 0, slot: int = 0) -> dict:
    """One turn of the model, read as it comes, so the clock and Stop end it at once."""
    body = {"messages": messages, "tools": tools, "stream": True, "max_tokens": 16000, **({"id_slot": slot} if slot >= 0 else {}), "chat_template_kwargs": {"enable_thinking": True}, **({"reasoning_budget_tokens": think} if think else {})}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    said = {"text": "", "think": "", "calls": {}}
    with urllib.request.urlopen(request, timeout=max(5, end - time.time())) as response:
        for raw in response:
            if stop():
                raise Stopped()
            if time.time() > end:
                raise OutOfTime()
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            delta = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
            said["text"] += delta.get("content") or ""
            said["think"] += delta.get("reasoning_content") or ""
            for part in delta.get("tool_calls") or []:
                call = said["calls"].setdefault(part.get("index", 0), {"id": "", "name": "", "arguments": ""})
                call["id"] = part.get("id") or call["id"]
                call["name"] += (part.get("function") or {}).get("name") or ""
                call["arguments"] += (part.get("function") or {}).get("arguments") or ""
    said["calls"] = [said["calls"][k] for k in sorted(said["calls"])]
    return said


def do(desk, name: str, args: dict, asked: list) -> str:
    """Runs one call of a file tool as it is. What the settings would ask is allowed and written down; a plain no stays a no."""
    if name not in NAMES:
        return f"error: there is no tool {name}"
    args = {k: v for k, v in args.items() if k not in HIDE}
    try:
        question = desk.gate(name, dict(args))
        if question:
            asked.append(str(question.get("summary"))[:200])
    except NotRun as exc:
        if not str(exc).startswith("Think twice"):
            return f"error: {exc}"
        asked.append(str(exc)[19:219])
    except Exception as exc:
        return f"error: {exc}"
    try:
        return str(desk.execute(name, args))
    except Exception as exc:
        return f"error: {exc if isinstance(exc, ValueError) else f'{type(exc).__name__}: {exc}'}"
