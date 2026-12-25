"""TOOL CARDS for the command desk: a program the app does not know is asked for its own help once, before it is used, and what it says about itself goes on a card (core/cards.py, kind "program").
A card informs. It never holds a command back and never changes one: help texts leave things out, and a wrong check is worse than none.
desk_help.py asks and reads; here is when that happens, what is kept, and what the worker gets to read of it."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import cards, desk_fix as fix, desk_help as helps, shell
from .desk_build import words
from .lang import signs

AT_ONCE, SLOW = 3, 20                                 # programs of one line; seconds from which on the card says how long it took
# What the shells, Python, git and node bring along: everybody knows how these are called.
COMMON = set("""python python3 py pip pip3 pytest unittest git node npm npx yarn pnpm powershell pwsh cmd curl wget
export source grep egrep sed awk head tail touch which chmod chown sudo test time env nohup xargs wc uniq tr cut basename dirname ln man bash sh zsh true false printf let local declare read eval exec trap wait
cat ls rm cp mv find seq tee diff stat file du df date sleep kill ps id tar gzip unzip make
cd dir echo type copy move del erase ren md rd rmdir mkdir cls set unset setlocal endlocal call start pause exit rem title ver path pushd popd assoc ftype mklink xcopy robocopy attrib findstr sort more tree where whoami hostname tasklist taskkill ipconfig ping systeminfo timeout choice chcp net sc reg
gci gc gi gp sl sp ni ri mi ci cpi mp iwr irm iex icm select sls foreach measure group ft fl oh sleep gps saps spps gcm gal sal nal gm gsv write clear pwd history h r param throw switch until""".split()) | signs.CODE
_told: dict[str, set] = {}                            # chat -> the cards it has been shown, and what it was not allowed to ask


class Call:
    """One program in a command line: how it was written, its card's name, the words behind it."""

    def __init__(self, word: str, args: list[str]) -> None:
        self.word, self.args = word, args
        self.name = re.sub(r"\.(?:exe|cmd|bat|com)$", "", word.replace("\\", "/").rsplit("/", 1)[-1], flags=re.I).lower()


def calls(command: str) -> list[Call]:
    """The programs of a line that are no common words. What can not be read for sure is left out: then there is no card, and nothing else happens."""
    rows, out = [re.split(r"<<|@['\"]\s*\n", str(command or ""), maxsplit=1)[0]], []
    for sign in (";", "\n", "&&", "||", "|"):
        rows = [part for row in rows for part in shell._split(row, sign)]
    for row in rows:
        row = re.sub(r"^\s*\$[\w:]+\s*=\s*", "", row)                     # $out = tool --x
        row = re.sub(r"^\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:&\s*)?", "", row)   # A=1 tool, & 'my tool.exe'
        quoted, said = row[:1] in ("'", '"'), words(row)
        word = said[0] if said else ""
        if not re.fullmatch(r"[\w.+\-\\/: ()~]+" if quoted else r"[\w.+\-\\/:~]+", word) or not re.search(r"[A-Za-z]", word):
            continue
        if re.fullmatch(r"[A-Z][A-Za-z]+-[A-Z]\w+", word) or re.search(r"\.(?:pyw?|[cm]?js|ts|ps1|sh)$", word, re.I):
            continue                                  # a cmdlet belongs to PowerShell; a script is started by the project
        call = Call(word, said[1:])
        if call.name and call.name not in COMMON and call.name not in {c.name for c in out}:
            out.append(call)
    return out[:AT_ONCE]


class Cards:
    """The tool cards of one desk. have: name -> what is known; refused: name -> why it may not be asked; of: command -> its programs. A card counts in every project: a program is the same everywhere."""

    def __init__(self, desk) -> None:
        self.desk, self.have, self.refused, self.of = desk, {}, {}, {}
        access = getattr(desk.runner, "access", None)
        self.told = _told.setdefault(access.chat_id, set()) if isinstance(getattr(access, "chat_id", None), str) else set()

    # ---------- before the command ----------
    def before(self, built) -> None:
        """After the gate said yes to the command itself: nobody is asked about a program that may not run anyway."""
        if built.tests:
            return
        found = {}
        for call in calls(built.text):
            place = self.place(call.word, built.cwd)
            if place is None or self.desk.root in (*place.parents, *place.resolve().parents):
                continue                              # not there: the shell says so itself. Of the project: the worker has its code
            found[call.name] = call
            old, stamp = self.kept(call.name), helps.stamp(place)
            if old and old.get("stamp") == stamp or call.name in self.refused or f"no {call.name}" in self.told or self.desk.left() < 5:
                continue
            known = helps.learn(self.desk, call, place, built)
            if isinstance(known, str):
                self.refused[call.name] = known
                continue
            known["stamp"] = stamp
            if old:                                   # what the app saw itself is still true
                known.update({k: old[k] for k in ("slow",) if k in old})
                self.told.discard(call.name)
            self.keep(call.name, known, "a new version of the program" if old else "read from its own help")
        self.of[built.text] = found

    def place(self, word: str, cwd: Path) -> Path | None:
        """Where the program is, looked for the way the command will find it."""
        try:
            if re.search(r"[\\/]", word):
                found = shutil.which(str(Path(cwd) / Path(word).expanduser()))
            else:
                run, more = self.desk.runner, self.desk.more
                args = run.prepare("run_command", {"command": "", "env": more.get("env"), "path": more.get("path")})[0] if run else {}
                found = shutil.which(word, path=shell.environment(run.opt, args["env"], args["path"])["PATH"] if run else None)
            return Path(found).absolute() if found else None
        except (OSError, RuntimeError, ValueError, TypeError):
            return None

    # ---------- the card ----------
    def row(self, name: str) -> dict | None:
        """The card in the memory. No runner = no memory was opened."""
        try:
            return next(iter(cards.find(name, None, exact=True)), None) if self.desk.runner else None
        except Exception:                             # no memory: the card lives as long as this desk
            return None

    def kept(self, name: str) -> dict | None:
        if name not in self.have and (row := self.row(name)) and isinstance(row["card"].get("known"), dict):
            self.have[name] = row["card"]["known"]
        return self.have.get(name)

    def keep(self, name: str, known: dict, why: str, one: dict | None = None) -> None:
        """one: a fix that worked."""
        self.have[name] = known
        row = self.row(name)
        if not self.desk.runner or row and row["kind"] != "program":
            return                                    # a recipe of the same name is left alone
        card = {**(row["card"] if row else {}), "known": known}
        if one:
            card["fixes"] = [*(card.get("fixes") or []), one][-20:]
        try:
            cards.save(name, "program", card, "fix: " + one["find"] + " -> " + one["put"] if one else "how this program is called", why, "the app", None, "kept")
            self.desk.log(f"DESK: tool card of {name}: {why}")
        except Exception as exc:                      # book-keeping never stops the work
            self.desk.log(f"DESK: the tool card of {name} could not be kept: {type(exc).__name__}: {exc}")

    # ---------- after the command ----------
    def after(self, built, output: str, seconds: float) -> None:
        """How long it takes is something only running it shows."""
        found = [n for n in self.of.get(built.text, {}) if n in self.have]
        if len(found) != 1 or seconds < SLOW or seconds < 1.5 * self.have[found[0]].get("slow", 0):
            return
        self.keep(found[0], {**self.have[found[0]], "slow": int(seconds)}, f"it took {int(seconds)} seconds")

    def fixes(self, name: str) -> list[dict]:
        row = self.row(name)
        return list(row["card"].get("fixes") or []) if row and row["kind"] == "program" else []

    def known(self, built) -> list:
        """What helped before with these programs, in any project."""
        out = []
        for name in self.of.get(built.text, {}):
            for one in reversed(self.fixes(name)):
                new, used, _keep = cards.fix(built.text, [one])
                if used:
                    out.append(fix.Fix(new, built.cwd, one.get("why") or "helped before", by="card"))
        return out

    def fixed(self, first, new, one) -> None:
        """A mended command worked. On the program's card goes what is true everywhere: a switch that is written another way. The rest is on the card of this project (desk_fix.keep)."""
        found = list(self.of.get(new.text, {}))
        find, put = fix.difference(first.text, new.text)
        if len(found) != 1 or found[0] not in self.have or not re.match(r"[-/]\w|--\w", find) or not put or len(find + put) > 200 or re.search(r"[\\/:]\w*[\\/]", put) or re.search(r"\{[a-z]\}", find + put):
            return
        if any((f.get("find"), f.get("put")) == (find, put) for f in self.fixes(found[0])):
            return
        opt = getattr(self.desk.runner, "opt", None)
        if opt is not None:
            cards.may("fix", opt)
        self.keep(found[0], self.have[found[0]], "it was wrong before and worked like this", {"find": find, "put": put, "keep_first": "", "keep_last": "", "why": one.why[:160]})

    # ---------- what is said ----------
    def lines(self, built, called_wrong: bool) -> str:
        """For the worker: the card once in a chat; and when the call may have been wrong, the switches the help does not name."""
        out = []
        for name, call in self.of.get(built.text, {}).items():
            known = self.have.get(name)
            if name in self.refused:
                if f"no {name}" not in self.told:
                    out.append(f"[No tool card of {name}: the app was not allowed to ask it for its help ({self.refused[name]}).]")
                    self.told.add(f"no {name}")
                continue
            if not known:
                continue
            asks = bool(call.args) and all(re.fullmatch(r"--?help|-h|-\?|/\?|help|--?version|-V", a) for a in call.args)
            if name not in self.told and not asks:    # who asked for the help himself has it already
                out.append(helps.short(name, known, self.fixes(name)))
            self.told.add(name)
            if called_wrong:
                out.append(helps.strange(name, known, call.args))
        return "\n".join(x for x in out if x)

    def for_question(self, built) -> str:
        """For the model that mends a command."""
        return "\n".join(f"The help of {n} says:\n{self.have[n]['help'][:2500]}" for n in self.of.get(built.text, {}) if self.have.get(n, {}).get("help"))
