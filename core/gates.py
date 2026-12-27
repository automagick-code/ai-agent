"""GATES (his idea, 12-25 16:22): the app sees what the worker is about to do and puts in what is missing, at the moment it counts. Nobody has to remember a rule. Each gate speaks ONCE for one thing: who does the same again after it, does it.
Only what can be seen in the call itself: nothing is judged, no model is asked. Not in the real chat yet; compared in tasks/step_cases.py (ways "+gate")."""
from __future__ import annotations

import re
from pathlib import Path

INSTALL = re.compile(r"\b(?:winget(?:\.exe)?\s+install|choco\s+install|scoop\s+install|pip3?\s+install|npm\s+(?:install|i)\s+(?:-g|--global))\s+(.+?)(?:[;&|\n]|$)", re.I)
CODE = re.compile(r"\.(?:py|js|ts|cs|ps1|bat|c|cpp|java|go|rs)$", re.I)
MAKES = re.compile(r"\b(?:write|make|build|create|program|code|want|need|plan)\w*\b[^.!?]{0,60}\b(?:program|script|app|game|tool|web ?page|bot)\b|\bnew project\b", re.I)
KNOWN = re.compile(r"\b(?:convert|render|compress|resiz|merg|encod|decod|decompil|disassembl|transcri|ocr|download|cut (?:a |the )?(?:film|video|sound)|take (?:\w+ ){1,4}apart|back ?up)\w*", re.I)      # what finished programs do well. Elsewhere this gate was wrong nine times of nine (12-26)
MOVES = re.compile(r"\b(?:move-item|copy-item|rename-item|new-item|robocopy|move|copy|ren)\b", re.I)
LONG = 25                                             # lines: shorter ones are a quick look, not a program
LOOKED = re.compile(r"\bwhere(?:\.exe)?\s|get-command|gcm\s|winget\s+(?:search|list)", re.I)


def wanted(command: str) -> list[str]:
    """What an install command brings, by its plain name: winget install --id Gyan.FFmpeg -e -> ffmpeg."""
    m = INSTALL.search(command)
    if not m:
        return []
    words, out, skip = re.findall(r"[^\s'\"]+", m[1]), [], False
    for w in words:
        if skip:
            skip = False
        elif w.startswith("-"):
            skip = w.lower() in ("--version", "-v", "--source", "-s", "--scope", "-l", "--location", "-r", "-i", "--index-url")
        elif not re.search(r"[\\/]|\.(?:txt|whl|toml)$|^\.$", w):
            out.append(re.split(r"[=<>\[@]", w)[0].split(".")[-1].lower())
    return [w for w in out if w]


class Gates:
    """here(name) -> where it stands on this PC, or "". One for each whole job."""


    def __init__(self, here) -> None:
        self.put_in = False                           # True: an install on the way gets its small steps (core/plan_walk.py between)
        self.wish = ""                                # his first message
        self.here, self.told, self.looked, self.bad, self.fixes = here, set(), False, {}, []

    def before(self, name: str, args: dict, card: str = "") -> str:
        """"" = go on; else why it waits, in words for the worker."""
        args = args if isinstance(args, dict) else {}
        command = str(args.get("command") or args.get("target") or "") if name in ("run", "run_command") else ""
        self.looked = self.looked or name in ("web_search", "web_fetch") or bool(LOOKED.search(command))
        for what in wanted(command):
            place = self.here(what) if ("install", what) not in self.told else ""
            if place:
                self.told.add(("install", what))
                return f"NOT RUN: {what} is on this PC already: {place}. Use that one: read its help first. Is it really not good enough (say why), then run the same command again."
        if wanted(command) and card != "get_ready" and ("steps", command) not in self.told and self.put_in:
            self.told.add(("steps", command))
            return f"STEPS: {wanted(command)[0]}"
        text = str(args.get("content") or "")
        moves = re.search(r"\.(?:ps1|bat|cmd)$", str(args.get("path") or ""), re.I) and MOVES.search(text)      # a few lines that move his files are the work itself (12-26)
        moves = moves or MAKES.search(self.wish) or re.search(r"\bshutil\.|\bos\.(?:rename|replace)\b|\.rename\(", text)      # he asked for a program, or it moves his files
        if not moves and not Path(str(args.get("path") or "")).is_file() and (not self.wish or KNOWN.search(self.wish)) and name == "write_file" and CODE.search(str(args.get("path") or "")) and text.count("\n") >= LONG and card not in ("coding", "workflow") and not self.looked and ("own", "") not in self.told:
            self.told.add(("own", ""))
            return ("NOT WRITTEN: this step is not about making a program, and nobody has looked yet whether there is one that does this. First look: on this PC, then on the web how it is usually done and with which program. "
                    "There is one: use it, or need_first to get it. There is none: say so and write it again.")
        return ""

    def after(self, name: str, args: dict, got: str) -> None:
        """What failed and then worked in the same step with the same program: that is worth keeping."""
        if name not in ("run", "run_command"):
            return
        command = str(args.get("command") or args.get("target") or "").strip()
        word = re.match(r"(?:&\s*)?['\"]?([^'\"\s]+)", command)
        word = re.split(r"[\\/]", word[1])[-1].lower() if word else ""
        if not word:
            return
        if re.match(r"\W*(?:error|FAILED)", got):
            lines = [x.strip() for x in got.splitlines()[1:] if x.strip()]
            self.bad[word] = (command, next((x for x in lines if re.search(r"error|invalid|not found|missing|unknown", x, re.I)), lines[0] if lines else "")[:200])
        elif word in self.bad and self.bad[word][0] != command:
            wrong, why = self.bad.pop(word)
            self.fixes.append(f"works: {command}  (did not work: {wrong}, because: {why})")

    def closing(self) -> str:
        """For the result of a step, and for the planner: what was mended on the way."""
        said, self.fixes, self.bad = self.fixes, [], {}
        return "Mended on the way, keep it in the workflow: " + "; ".join(x.removeprefix("(told) ") for x in said) if said else ""
