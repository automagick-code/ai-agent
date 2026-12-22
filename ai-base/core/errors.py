"""A tool that fails twice gets its cause looked for, instead of being retried blindly."""
from __future__ import annotations

import re

from agent_memory import tasks

FIX_AT, STOP_AT = 2, 5          # second failure: find the cause. Three more tries after that: ask for help
_SEARCH = re.compile(r"^\s*(findstr|find|where)\b", re.IGNORECASE)      # "nothing found" is not a fault

_LOOKS = re.compile(r"(?:^|[&|(]\s*|\s)(del|erase|dir|where|findstr|find|if\s+exist|ls|rm|type|cat|get-childitem|get-item|get-content|remove-item|test-path)\b", re.IGNORECASE)
_LAST = re.compile(r"(?:^|[|;&]\s*)(findstr|find|where|fc|grep|select-string)\b[^|;&]*$", re.IGNORECASE)      # ends in a search: exit code 1 = no match
_ABSENT = ("file not found", "could not find ", "cannot find the file specified", "because it does not exist", "no such file or directory")
_REAL = ("traceback", "error:", "not recognized", "access is denied", "syntax", "failed")
_DONT = re.compile(r"\b(?:do\s+not|don'?t|dont|never|without|no)\s+(?!forget|fail|miss)(?:[\w']+[ ,]+){0,6}?"
                   r"(?:sav(?:e|ing)|writ(?:e|ing)|add(?:ing)?|mak(?:e|ing)|creat(?:e|ing)|remember(?:ing)?)?\s*"
                   r"(?:(?:a|any|new|the|to)\s+)*(?:memor(?:y|ies)|remember)\b", re.IGNORECASE)
STREAK = 3                      # programs that failed in a row, with or without edits in between
_UNIX = {"grep": "search_files", "rg": "search_files", "sed": "read_file (with start_line and end_line) or edit_file",
         "awk": "read_file", "cat": "read_file", "head": "read_file", "tail": "read_file", "ls": "list_folder",
         "touch": "write_file", "which": "the command where", "rm": "the delete tool", "cp": "the command copy",
         "mv": "the command move", "export": "the command set", "sqlite3": "query_database"}
STEP_BACK = ("[check] This is an automatic note from the app, NOT the user. {count} commands in a row have failed. Stop patching "
             "the last one. Say in one line what you are really trying to find out or do. Then take the simplest tool for "
             "it: search_files to find, read_file to read, query_database to look in a database, edit_file to change. "
             "If it needs a script, read the code it uses first, and run a small part before the whole.")
SAVE = " When it works, save it with the memory tool (type tool, tool {name}): what failed, why, and the form that works."

PROMPT = ("[check] This is an automatic note from the app, NOT the user. The tool {name} has now failed twice. "
          "Do not send a variation of the same call. Find the CAUSE first: read the error again, then check the "
          "saved tool items, the path, the names used and the shell syntax; search the web if it is not yours. "
          "Then do it another way.")


def harmless(name: str, args: dict, result: str) -> bool:
    """A command that only says a file is not there (after a clean-up, or a look around) is an answer, not a fault."""
    if str(result).startswith(("There is no file or folder ", "ERROR: There is no file or folder ")):
        return True             # it was told what is there instead
    if str(result).startswith(("NOT RUN", "ERROR: NOT RUN")):
        return True             # held back by the user's own switches
    if name == "web_fetch":
        return True             # 12-20: a page that is gone, blocked or unreadable is an answer about that page, not a stuck step
    command, said = str(args.get("command") or ""), str(result).lower()
    said, ended = re.subn(r"^(error: )?exit code 1\b( \[\w+\])?", "", said)
    said = re.sub(r"\n\[[^\n]*\]", "", said)          # the app's own remarks
    if name == "run_command" and ended and not said.strip() and _LAST.search(command.strip()):
        return True             # it searched, and there was no match
    return (name == "run_command" and bool(_LOOKS.search(command)) and any(a in said for a in _ABSENT)
            and not any(r in said for r in _REAL))


def advise(name: str, args: dict, result: str) -> str:
    """The next move, put right under the error, where the model reads it."""
    if name == "web_fetch":
        return ("Next: that page can't be read. Don't guess addresses: open another page from your search results, "
                "or search again with other words. Keep going; this is not a reason to stop or ask the user.")
    if name != "run_command":
        return ""
    command, low = str(args.get("command") or ""), result.lower()
    inline = re.search(r"\bpython[\w.]*\"?\s+(?:-\w+\s+)*-c\b", command, re.IGNORECASE)
    if "sqlite" in command.lower() or "no such column" in low or "no such table" in low:
        return "Next: use query_database on the .db file. Without sql it lists every table and its real column names."
    if inline and ("syntaxerror" in low or "unterminated" in low or "nameerror" in low or "error" not in low):
        return ("Next: the terminal changes quotes and % inside python -c. Do not fix the quotes: write_file a small .py "
                "file and run that.")
    unknown = re.search(r"'\"?([^'\"]+)\"?' is not recognized|(?:^|: )([\w.-]+): (?:command )?not found", result)
    if unknown:
        word = (unknown[1] or unknown[2]).strip()
        use = _UNIX.get(word.lower().removesuffix(".exe"))
        return f"Next: Windows has no {word}. Use {use}." if use else (
            f"Next: Windows does not find {word}. Check that it is installed (where {word}) or give its full path.")
    module = re.search(r"No module named '([\w.]+)'", result)
    if module:
        return (f"Next: this Python cannot see {module[1]}. If it is the project's own code, look where it is (search_files) "
                "and run from that folder, or add the folder to sys.path. If it is a package, check that this is the project's Python.")
    if "can't open file" in low or "cannot find the path" in low or "cannot find the file" in low:
        return "Next: the path is wrong. Look with list_folder, or set cwd; do not guess again."
    if "stopped after" in low:
        return "Next: it never ended. Run something that ends by itself, or only a part of it."
    if "traceback" in low:
        return "Next: the last line says what went wrong and the lines above say where. Read that code before you change anything."
    return ""


def no_saving(message: str) -> bool:
    """Did the user say not to save memories?"""
    return bool(_DONT.search(str(message or "")))


class Watch:
    """One per reply."""

    told = 0

    def __init__(self, open_fix=None, quiet: bool = False) -> None:      # quiet: the user said not to save
        self.quiet = quiet
        self.open_fix, self.count, self.due = open_fix, {}, []
        self.streak = 0

    def result(self, name: str, args: dict, ok: bool, text: str = "") -> bool:
        """Note one tool result. True = it keeps failing and it is time to stop.
        A test run that ran and reported failing tests is an answer, not a broken command (12-18: "failed twice, stop patching" after test runs)."""
        if not ok and name == "run_command" and re.search(r"(?m)^Ran \d+ tests?|^FAILED \(|^(?:FAIL|ERROR): test|\b\d+ (?:passed|failed)\b", str(text or "")):
            ok = True
        if ok:
            if name == "run_command":
                self.streak = 0
            self.count.pop(name, None)
            return False
        if name == "run_command" and _SEARCH.match(str(args.get("command", ""))):
            return False
        self.streak += name == "run_command"
        self.count[name] = self.count.get(name, 0) + 1
        if self.count[name] == FIX_AT:
            self.due.append(name)
        return self.count[name] >= STOP_AT

    def clear(self) -> None:
        self.count.clear()

    def messages(self) -> list:
        """What to tell the model now (after all the results of this turn)."""
        out = []
        for name in self.due:
            if self.open_fix:
                self.open_fix(name)
            out.append({"role": "user", "content": (PROMPT + ("" if self.quiet else SAVE)).format(name=name)})
        self.due = []
        if not out and self.streak and self.streak % STREAK == 0 and self.streak != self.told:
            self.told = self.streak
            out.append({"role": "user", "content": STEP_BACK.format(count=self.streak)})
        return out


def open_fix(job, name: str) -> None:
    """A "fix: <tool>" subtask under the current task. The job comes back to the task after it."""
    active = tasks.get_active(job.goal_id) if job.goal_id else None
    if active and not active["title"].startswith("fix: "):
        tasks.set_active(tasks.add_task(job.goal_id, f"fix: {name}", parent_id=active["id"], priority=1000))
