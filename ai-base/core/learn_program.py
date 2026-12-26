"""LEARN A PROGRAM (his go, 12-25 21:54): "learn Ghidra" becomes a job with fixed steps: its help, the maker's pages, tries on a small example, a manual, and the manual followed once.
The steps are a workflow file he and the model can refine (_workflows/Learn a program.md). The manual stands in _manuals, belongs to no project, and the tool card of the program points to it.
What the command desk mends later is added at its end by the app."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from . import home, plan_text

NAME = "Learn a program"
WISH = re.compile(r"^\W*(?:(?:please|ok(?:ay)?|now|can you|could you|i want you to|let'?s)\W+)*(?:learn|study|get to know)\s+(?:how\s+to\s+(?:use|operate|work\s+with)\s+|to\s+use\s+|(?:the\s+)?(?:program|tool)\s+)*(?:the\s+(?:program|tool)\s+)?[\"'\u201c]?([\w][\w+.#-]*(?:(?-i: [A-Z0-9])[\w+.#-]*){0,3})[\"'\u201d]?(?=\s*(?:$|[.,;:!?\n(]|\b(?:and|so|then|from|by|for|on|it|with|well|properly)\b))", re.I)
NOT = re.compile(r"^(?:it|this|that|these|what|why|how|who|where|when|from|about|me|my|to|the|a|an|more|something|everything|all|by|as|if|whether|which|your|our|his|their|some|any|new)\b", re.I)
LATER = "## Found out later"
STEPS = """# Learn a program
How the agent learns to use a program. {program} is its name, {manual} the file it writes. Change the steps as you like; the app reads them each time.

1. Where is {program} on this PC, and which version? Look, do not install. Not here: say how it would be installed and ask the user.
2. Read its own help, all of it that matters: the help switch, README and docs in its folder, examples it brings along. Is there a way to use it without its window? Note exact names and switches.
3. Read the maker's own pages on the web (three to six pages): how to use it from the command line, the usual jobs, the usual errors. Note the addresses.
4. Try the main things on a SMALL example of your own in this job's folder: the two or three jobs people use it for. Keep each command that worked, word for word, and each that failed with its error.
5. Write the manual {manual}. First line: "# {program}: " and in a few words what it is good for. Second line: "Commands: " and every name it is started by, with commas ({program} itself too). Then: where it is and its version; how to start it with and without its window; each job as an exact command with blanks, and what comes out; what goes wrong and what helps; what was not tried; addresses. Only what you saw or tried. About 100 to 300 lines.
6. Follow the manual on another small example, word by word, as if you knew nothing else. Mend in the manual what did not fit.
"""


def place(base, trial: bool, name: str) -> Path | None:
    top = home.work(base, trial)
    return top / name if top else None


def file_for(base, trial: bool, program: str) -> Path | None:
    top = place(base, trial, "_manuals")
    return top / f"{re.sub(r'[^\w.+-]+', '-', program).strip('-.').lower()[:60] or 'program'}.md" if top else None


def asked(text: str) -> str:
    """The program he wants learned, or ""."""
    m = WISH.match(" ".join(str(text).split()))
    name = m[1].strip(" .") if m else ""
    return "" if not name or NOT.match(name) else name


def steps(base, trial: bool, program: str) -> list[str]:
    at = place(base, trial, "_workflows")
    manual = file_for(base, trial, program)
    if not at or not manual:
        return []
    at.mkdir(parents=True, exist_ok=True)
    manual.parent.mkdir(parents=True, exist_ok=True)
    file = at / f"{NAME}.md"
    if not file.is_file():
        file.write_text(STEPS, encoding="utf-8")
    got = plan_text.read(file.read_text(encoding="utf-8", errors="replace"))["steps"] or plan_text.read(STEPS)["steps"]
    return [f"{s['step']}{' DONE WHEN: ' + s['done_when'] if s['done_when'] else ''}".replace("{program}", program).replace("{manual}", str(manual)) for s in got]


def begin(base, trial: bool, s) -> str:
    """A new wish "learn X": its steps are laid out by the app. "" = it is something else."""
    node = s.here
    if s.over or s.walk or not node or node["parent"] or s.kids(node) or node.get("asked_learn"):
        return ""
    node["asked_learn"] = True
    program = asked(node["what"])
    rows = steps(base, trial, program) if program else []
    if not rows:
        return ""
    for r in rows:
        s.add(node["id"], r, "app")
    s.event(f"LEARN {program}: {len(rows)} steps from the workflow \"{NAME}\"")
    s.go_to(s.kids(node)[0])
    old = file_for(base, trial, program)
    known = f" There is a manual already ({old}): read it first, keep what is right, and make it better." if old.is_file() else ""
    return f"[The app] This job has fixed steps. You get them one at a time.{known}\n{s.brief()}"


# ---------- the manuals ----------
def manuals(base, trial: bool) -> list[dict]:
    top = place(base, trial, "_manuals")
    out = []
    for p in sorted(top.glob("*.md")) if top and top.is_dir() else ():
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        names = next((ln.split(":", 1)[1] for ln in lines[:8] if re.match(r"\W*commands?\W*:", ln, re.I)), "")
        words = {re.sub(r"\.(?:exe|bat|cmd|py|ps1)$", "", w.strip(" `*\"'").lower()) for w in re.split(r"[,;]", names)} | {p.stem.lower()}
        out.append({"path": str(p), "name": p.stem, "about": next((ln.strip("# ").strip()[:110] for ln in lines if ln.strip("# ").strip()), p.stem), "commands": sorted(w for w in words if w), "lines": len(lines)})
    return out


def of(base, trial: bool, command: str) -> dict | None:
    name = re.sub(r"\.(?:exe|bat|cmd|py|ps1)$", "", str(command).lower())
    return next((m for m in manuals(base, trial) if name in m["commands"]), None)


def note(base, trial: bool) -> str:
    """For the start of every new chat."""
    rows = manuals(base, trial)[:30]
    return "\nManuals you wrote for programs on this PC (before you use one of them, read the part you need):\n" + "\n".join(f"- {m['about']} ({m['path']}, {m['lines']} lines)" for m in rows) if rows else ""


def found_out(base, trial: bool, command: str, line: str) -> bool:
    """A mended command goes to the end of the manual, once."""
    m = of(base, trial, command)
    if not m:
        return False
    path = Path(m["path"])
    text = path.read_text(encoding="utf-8", errors="replace")
    line = " ".join(line.split())[:400]
    if line in text or text.count("\n- 20") >= 60:
        return False
    path.write_text(f"{text.rstrip()}\n{'' if LATER in text else chr(10) + LATER + chr(10)}- {date.today()}: {line}\n", encoding="utf-8")
    return True
