"""A tool that fails twice gets its cause looked for, instead of being retried blindly."""
from __future__ import annotations

import re
import shutil

FIX_AT, STOP_AT = 2, 5          # second failure: find the cause. Three more tries after that: ask for help
_SEARCH = re.compile(r"^\s*(findstr|find|where)\b", re.IGNORECASE)      # "nothing found" is not a fault

_LOOKS = re.compile(r"(?:^|[&|(]\s*|\s)(del|erase|dir|where|findstr|find|if\s+exist|ls|rm|type|cat|get-childitem|get-item|get-content|remove-item|test-path)\b", re.IGNORECASE)
_LAST = re.compile(r"(?:^|[|;&]\s*)(findstr|find|where|fc|grep|select-string)\b[^|;&]*$", re.IGNORECASE)      # ends in a search: exit code 1 = no match
_QUIET = re.compile(r"\b(?:get-command|gcm|get-process|get-service|get-package|get-childitem|get-item|get-itemproperty|resolve-path)\b[^;\n]*silentlycontinue", re.IGNORECASE)      # told to keep still: nothing said = nothing there
_ABSENT = ("file not found", "could not find ", "cannot find the file specified", "because it does not exist", "no such file or directory")
_REAL = ("traceback", "error:", "not recognized", "access is denied", "syntax", "failed")
STREAK = 3                      # programs that failed in a row, with or without edits in between
_READ, _LIST = (("read_file", "{}"), ("", "Get-Content")), (("list_folder", "{}"), ("", "Get-ChildItem"))
_FIND = (("search_files", "{}"), ("", "Select-String"))
_UNIX = {"grep": _FIND, "rg": _FIND, "sed": (("read_file", "{} (with start_line and end_line) or a small Python file"),), "awk": _READ, "cat": _READ, "head": _READ, "tail": _READ, "ls": _LIST,
         "touch": (("write_file", "{}"), ("", "New-Item")), "which": (("", "the command where"),), "rm": (("delete", "the {} tool"),), "cp": (("", "the command copy"),),
         "mv": (("", "the command move"),), "export": (("", "$env:NAME='value'"),), "sqlite3": (("query_database", "{}"), ("", "a small Python file with sqlite3"))}
_JOBS = (("search_files", "{} to find"), ("read_file", "{} to read"), ("query_database", "{} to look in a database"), ("edit_file", "{} to change"))
OTHER = {"wget": "curl", "7z": "tar", "unzip": "tar", "zip": "tar", "jq": "python", "perl": "python", "ruby": "python", "bash": "powershell", "pwsh": "powershell", "yarn": "npm", "pnpm": "npm", "bun": "node", "deno": "node", "magick": "ffmpeg", "convert": "ffmpeg", "choco": "winget", "scoop": "winget", "uv": "python", "conda": "python"}
_SAME = {"search_files": "find", "run_command": "run"}      # the command desk shows these under another name (chat_desk.py)
STEP_BACK = ("[check] This is an automatic note from the app, NOT the user. {count} commands in a row have failed. Stop patching "
             "the last one. Say in one line what you are really trying to find out or do. Then take the simplest tool for "
             "it{tools}. "
             "If it needs a script, read the code it uses first, and run a small part before the whole.")

PROMPT = ("[check] This is an automatic note from the app, NOT the user. The tool {name} has now failed twice. "
          "Do not send a variation of the same call. Find the CAUSE first: read the error again, then check the "
          "path, the names used and the shell syntax{web}. "
          "Then do it another way.")


def harmless(name: str, args: dict, result: str) -> bool:
    """A command that only says a file is not there (after a clean-up, or a look around) is an answer, not a fault."""
    if name != "edit_file" and str(result).startswith(("There is no file or folder ", "ERROR: There is no file or folder ")):
        return True             # it was told what is there instead
    if str(result).startswith(("NOT RUN", "ERROR: NOT RUN")):
        return True             # held back by the user's own switches
    if name == "web_fetch":
        return True             # 12-20: a page that is gone, blocked or unreadable is an answer about that page, not a stuck step
    command, said = str(args.get("command") or ""), str(result).lower()
    said, ended = re.subn(r"^(error: )?exit code 1\b( \[\w+\])?", "", said)
    said = re.sub(r"\n\[[^\n]*\]", "", said)          # the app's own remarks
    if name == "run_command" and ended and not said.strip() and (_LAST.search(command.strip()) or _QUIET.search(command)):
        return True             # it searched, and there was no match
    return (name == "run_command" and bool(_LOOKS.search(command)) and any(a in said for a in _ABSENT)
            and not any(r in said for r in _REAL))


def there(tool: str, have) -> str:
    """What this tool is called in this chat, "" = he switched it off, so nobody is sent there. have: the names of the tools the model has, None = not known."""
    return tool if have is None or tool in have else _SAME[tool] if _SAME.get(tool) in have else ""


def _use(have, ways) -> str:
    """The first of these ways that is there."""
    return next((text.format(called) for tool, text in ways if (called := there(tool, have) if tool else " ")), "")


def _unknown(word: str, have) -> str:
    """The shell does not know this word: what does the same and IS here?"""
    plain = word.lower().replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".exe")
    if plain in _UNIX:
        use = _use(have, _UNIX[plain])
        return f"Next: Windows has no {word}." + (f" Use {use}." if use else " The tool for that is switched off by the user: go on without it.")
    if shutil.which(word):
        return f"Next: {word} is on this PC, but this shell did not find it: {shutil.which(word)}. Give that full path."
    other = OTHER.get(plain, "")
    return f"Next: {word} is not found on this PC, so no other way of writing it helps. " + (f"{other} is here and can do much of that." if other and (other == "python" or shutil.which(other)) else "Do it with what is here, or say in your report that it is missing.")


def advise(name: str, args: dict, result: str, have=None) -> str:
    """The next move, put right under the error, where the model reads it. Only ways that are there: no tool that is switched off, no program that is not on this PC."""
    if name == "web_fetch":
        again = ", or search again with other words" if there("web_search", have) else ""
        return f"Next: that page can't be read. Don't guess addresses: open another page from your search results{again}. Keep going; this is not a reason to stop or ask the user."
    if name != "run_command":
        return ""
    command, low = str(args.get("command") or ""), result.lower()
    inline = re.search(r"\bpython[\w.]*\"?\s+(?:-\w+\s+)*-c\b", command, re.IGNORECASE)
    if "sqlite" in command.lower() or "no such column" in low or "no such table" in low:
        if db := there("query_database", have):
            return f"Next: use {db} on the .db file. Without sql it lists every table and its real column names."
        return "Next: ask the database itself first: a small Python file that prints SELECT name, sql FROM sqlite_master."
    if inline and ("syntaxerror" in low or "unterminated" in low or "nameerror" in low or "error" not in low):
        return ("Next: the terminal changes quotes and % inside python -c. Do not fix the quotes: " + (_use(have, (("write_file", "{} a small .py file and run that."),)) or "leave the inner quotes out, or use the other kind."))
    unknown = re.search(r"'\"?([^'\"]+)\"?' is not recognized|(?:^|: )([\w.-]+): (?:command )?not found", result)
    if unknown:
        return _unknown((unknown[1] or unknown[2]).strip(), have)
    module = re.search(r"No module named '([\w.]+)'", result)
    if module:
        return (f"Next: this Python cannot see {module[1]}. If it is the project's own code, look where it is ({_use(have, (*_FIND[:1], _LIST[1]))}) "
                "and run from that folder, or add the folder to sys.path. If it is a package, check that this is the project's Python.")
    if "can't open file" in low or "cannot find the path" in low or "cannot find the file" in low:
        return f"Next: the path is wrong. Look with {_use(have, _LIST)}, or start it in the right folder; do not guess again."
    if "stopped after" in low:
        return "Next: it never ended. Run something that ends by itself, or only a part of it."
    if "traceback" in low:
        return "Next: the last line says what went wrong and the lines above say where. Read that code before you change anything."
    return ""


class Watch:
    """One per reply."""

    told = 0

    def __init__(self, have=None) -> None:
        """have: the names of the tools the model has; None = not known."""
        self.have = have
        self.count, self.due = {}, []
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
            out.append({"role": "user", "content": PROMPT.format(name=name, web="; search the web if it is not yours" if there("web_search", self.have) else "")})
        self.due = []
        if not out and self.streak and self.streak % STREAK == 0 and self.streak != self.told:
            self.told = self.streak
            out.append({"role": "user", "content": STEP_BACK.format(count=self.streak, tools=": " + ", ".join(jobs) if (jobs := [text.format(n) for t, text in _JOBS if (n := there(t, self.have))]) else "")})
        return out
