"""The app looks after itself: no command may stop it or its model server, whatever the settings say."""
from __future__ import annotations

import os
import re

from . import procs
from .policy import NotRun


def own_programs() -> set[int]:
    """The app, what started it, and its model server. What a job started is not among them."""
    me = os.getpid()
    return {me, os.getppid(), *(p for p, name in procs.family(me).items() if re.search(r"llama", name, re.I))}


def protect(command: str) -> None:
    """Nobody stops this app or its model server, whatever the settings say (12-23: to free a port, the model picked the app itself)."""
    if not re.search(r"\b(?:taskkill|tskill|Stop-Process|spps|pkill|killall|kill)\b|\bos\.kill\(|\.(?:kill|terminate)\(\)", command, re.I):
        return
    own = {str(p) for p in own_programs()}
    if own & set(re.findall(r"\b\d+\b", command)) or re.search(r"\b(?:pythonw|llama-server|local.?agent)\b|(?:/IM|-Name|-n|killall|pkill)\s+[\"']?python", command, re.I):
        raise NotRun("this would stop the app you are working in (or its model). That is never allowed. Name the number of the one program that is meant, and make sure it is another one")
