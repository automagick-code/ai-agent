"""ONCE, 12-26: makes his own copy, Symphony, and turns this folder into the workshop (his go, 20:06; "no test junk in the new copy", 20:13).
Runs while the app is closed. The program comes clean from GitHub. His chats, projects, settings and the models move over; what tests left behind stays here. Goes something wrong: everything back, and the app starts as before.
What it did stands in logs/make_symphony.md: only names and numbers, never what is in a chat."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from core import self_update, which_copy  # noqa: E402

CONFIG = ("settings.json", "model_settings.json", "profiles.json", "roles", "speed.sqlite", "updates.json", "flag_help.json", "flag_seen.txt", "llama_ui.json", "web_cache.json", "web_cookies.txt", "web_search.json", "tools",
          "outside.json", "credentials.json", "browser_rules.json", "browser_back.json", "browser_details.json", "browser_extension_key", "help_seen.json", "bookmarks.json")
ONLY_HIS = ("outside.json", "credentials.json", "browser_rules.json", "browser_back.json", "browser_details.json", "browser_extension_key")
TEST = re.compile(r"^\s*(?:Test\b|Test:|try\b)", re.I)
TRY = re.compile(r"^try")


class Mover:
    def __init__(self, home: Path, here: Path = HERE, get=self_update._get, say=None) -> None:
        self.home, self.here, self.get, self.back, self.lines = Path(home), Path(here), get, [], []
        self.to = self.home / "Symphony"
        self.say_ = say

    def say(self, text: str) -> None:
        self.lines.append(f"- {time.strftime('%H:%M:%S')} {text}")
        (self.here / "logs").mkdir(exist_ok=True)
        (self.here / "logs" / "make_symphony.md").write_text("# Making Symphony\n" + "\n".join(self.lines) + "\n", encoding="utf-8")

    def move(self, old: Path, new: Path) -> bool:
        if not old.exists():
            return False
        if new.exists():
            raise OSError(f"{new} is there already")
        new.parent.mkdir(parents=True, exist_ok=True)
        for n in range(40):                           # something may still hold a file for a moment
            try:
                os.rename(old, new)
                break
            except PermissionError:
                if n >= 5 and old.is_dir():           # somebody looks into the folder: then file by file, the folders stay behind empty
                    return self.pieces(old, new)
                if n == 39:
                    raise
                time.sleep(1)
        self.back.append(lambda: os.rename(new, old))
        return True

    def pieces(self, old: Path, new: Path) -> bool:
        def one(a: Path, b: Path) -> None:
            for n in range(20):
                try:
                    return os.rename(a, b)
                except PermissionError:
                    if n == 19:
                        raise
                    time.sleep(1)
        for top, folders, names in os.walk(old):
            to = new / Path(top).relative_to(old)
            to.mkdir(parents=True, exist_ok=True)
            for name in [*names, *(f for f in folders if (Path(top) / f).is_symlink())]:
                a, b = Path(top) / name, to / name
                one(a, b)
                self.back.append(lambda a=a, b=b: os.rename(b, a))
        for top, _folders, _names in os.walk(old, topdown=False):
            try:
                os.rmdir(top)
            except OSError:
                pass
        if any(p.is_file() for p in old.rglob("*")) if old.is_dir() else False:
            raise OSError(f"something stayed in {old}")
        self.back.append(lambda: [(old / p.relative_to(new)).mkdir(parents=True, exist_ok=True) for p in [new, *new.rglob("*")] if p.is_dir()])
        self.say(f"{old.name}: moved file by file")
        return True

    # ---------- the steps ----------
    def flat(self) -> None:
        """What is not in git moves up one folder: ai-base goes."""
        old = self.here / "ai-base"
        if not old.is_dir():
            return
        for part in ("config", "cache"):
            try:
                self.move(old / part, self.here / part)
            except OSError as exc:                    # something holds it: a copy does it too
                self.say(f"{part} is copied, not moved ({exc})")
                shutil.copytree(old / part, self.here / part, dirs_exist_ok=True)
        (self.here / "logs").mkdir(exist_ok=True)
        for path in list((old / "logs").glob("*")) if (old / "logs").is_dir() else []:
            if not (self.here / "logs" / path.name).exists():
                self.move(path, self.here / "logs" / path.name)
        try:
            self.move(old, self.here / "archive" / f"ai-base-{time.strftime('%Y-%m-%d_%H%M')}")
        except OSError as exc:
            self.say(f"the empty folder ai-base stays for now ({exc})")
        self.rewrite([self.here / "config"], [(str(old), str(self.here))])
        self.back.clear()                             # this part stays, whatever happens later
        self.say("the folder ai-base is gone, everything stands in one folder")

    def program(self) -> None:
        if self.to.exists() and any(self.to.iterdir()):
            raise OSError(f"{self.to} is there already and is not empty")
        self.to.mkdir(exist_ok=True)
        self.back.append(lambda: shutil.rmtree(self.to, ignore_errors=True))
        version = which_copy.version(self.here)["version"]
        new = self_update.fetch(self.to, version, self.get)
        shutil.rmtree(self.to / "config", ignore_errors=True)      # only the note that it was fetched
        for path in new.iterdir():
            (shutil.copytree if path.is_dir() else shutil.copy2)(path, self.to / path.name)
        self.say(f"version {version} from GitHub: {len(self_update.files(self.to))} files")
        shutil.copytree(self.here / "python3152", self.to / "python3152", ignore=shutil.ignore_patterns("__pycache__"))
        self.say("Python")

    def runtime(self) -> None:
        """The llama.cpp versions in use and the listener."""
        shutil.copytree(self.here / "runtime", self.to / "runtime", ignore=shutil.ignore_patterns("*.zip", "*.part"))
        self.say(f"runtime: {', '.join(sorted(p.name for p in (self.to / 'runtime').iterdir()))}")

    def his(self) -> list[tuple[str, str]]:
        """Models, chats and projects: moved, on one disk that is one step each."""
        self.move(self.here / "Models", self.to / "Models") and self.say("models moved")
        self.move(self.home / "AgentChats", self.to / "Chats") and self.say("chats moved")
        self.move(self.home / "AI-Projects", self.to / "Projects") and self.say("projects moved")
        for name in ("Chats", "Projects"):
            (self.to / name).mkdir(exist_ok=True)
        return [(str(self.home / "AgentChats"), str(self.to / "Chats")), (str(self.home / "AI-Projects"), str(self.to / "Projects")), (str(self.here / "runtime"), str(self.to / "runtime")), (str(self.here / "Models"), str(self.to / "Models"))]

    def rewrite(self, places: list[Path], pairs: list[tuple[str, str]]) -> int:
        """The old folder names inside of the app's own files. Copies in undo and trash are his files: only their lists are touched."""
        keep, n = self.here / "logs" / "make_symphony_before", 0
        todo = []
        for place in places:
            todo += [p for p in place.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl") and not {"undo", "trash", "store"} & set(p.relative_to(place).parts[:-1])]
            todo += [p for p in [place / "trash" / "index.json", *place.glob("undo/*/*/*.json")] if p.is_file() and p.stat().st_size < 5_000_000 and self._ours(p)]
        for path in dict.fromkeys(todo):
            text = new = path.read_text(encoding="utf-8", errors="surrogateescape")
            for old, to in pairs:
                for a, b in ((old.replace("\\", "\\\\"), to.replace("\\", "\\\\")), (old, to), (old.replace("\\", "/"), to.replace("\\", "/"))):
                    new = re.sub(re.escape(a) + r"(?![\w-])", lambda m, b=b: b, new, flags=re.I)
            if new != text:
                n += 1
                kept = keep / f"{n}_{path.name}"
                keep.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, kept)
                path.write_text(new, encoding="utf-8", errors="surrogateescape")
                self.back.append(lambda path=path, kept=kept: shutil.copy2(kept, path))
        return n

    @staticmethod
    def _ours(path: Path) -> bool:
        """A list of the app (which file, which copy), not a copy of one of his files."""
        if path.name == "index.json" and path.parent.name == "trash":
            return True
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and isinstance(data.get("files"), list) and all(isinstance(f, dict) and "path" in f for f in data["files"])

    def database(self, pairs: list[tuple[str, str]]) -> None:
        file = self.to / "Chats" / "memory.db"
        if not file.is_file():
            return
        kept = self.here / "logs" / "make_symphony_before"
        kept.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(file)
        try:
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            copy = sqlite3.connect(self.to / "Chats" / "memory_before.db")
            c.backup(copy)
            copy.close()
            self.back.append(lambda: os.replace(self.to / "Chats" / "memory_before.db", file))
            n = 0
            for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                for _i, column, kind, *_ in c.execute(f'PRAGMA table_info("{table}")').fetchall():
                    if "TEXT" not in str(kind).upper():
                        continue
                    for old, to in pairs:
                        for a, b in ((old, to), (old.replace("\\", "\\\\"), to.replace("\\", "\\\\"))):
                            if a != b:
                                n += c.execute(f'UPDATE "{table}" SET "{column}"=REPLACE("{column}", ?, ?) WHERE instr("{column}", ?) > 0', (a, b, a)).rowcount
            junk = 0
            for id_, root in c.execute("SELECT id, root_path FROM projects WHERE root_path IS NOT NULL").fetchall():
                if self._test_place(root):
                    c.execute("DELETE FROM projects WHERE id=?", (id_,))
                    junk += 1
            c.commit()
            self.say(f"database: {n} folder names changed, {junk} projects of tests left out")
        finally:
            c.close()

    def _test_place(self, root: str) -> bool:
        low = str(root).replace("/", "\\").lower()
        return any(x in low for x in ("\\playground\\", "\\trials\\", "\\ai-base\\")) or low.rstrip("\\").endswith("\\playground")

    def junk(self) -> None:
        """Chats of tests go to the workshop: the runs of the test bench (try...) and those that are called "Test ..."."""
        chats, there = self.to / "Chats", self.here / "trials" / "Chats"
        list_, gone = chats / "chats.json", set()
        if list_.is_file():
            rows = json.loads(list_.read_text(encoding="utf-8"))
            all_ = rows if isinstance(rows, list) else rows.get("chats", [])
            bad = [c for c in all_ if isinstance(c, dict) and (TEST.match(str(c.get("title") or "")) or TRY.match(str(c.get("id") or "")))]
            gone = {str(c.get("id")) for c in bad}
            if bad:
                good = [c for c in all_ if c not in bad]
                before = list_.read_bytes()
                self.back.append(lambda: list_.write_bytes(before))
                there.mkdir(parents=True, exist_ok=True)
                self.back.append(lambda: (there / "chats.json").unlink())
                (there / "chats.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
                list_.write_text(json.dumps(good if isinstance(rows, list) else {**rows, "chats": good}, ensure_ascii=False), encoding="utf-8")
        n = 0
        for part in ("transcripts", "thinking", "stack", "undo", "chats_old", "checks", "pictures"):
            for path in list((chats / part).glob("*")) if (chats / part).is_dir() else []:
                name = path.name.split(".")[0]
                if TRY.match(name) or name in gone:
                    n += self.move(path, there / part / path.name)
        self.say(f"tests stay in the workshop: {len(gone)} chats of the list, {n} files and folders of test runs")

    def settings(self) -> None:
        a, b = self.here / "config", self.to / "config"
        b.mkdir(exist_ok=True)
        for name in CONFIG:
            if (a / name).is_dir():
                shutil.copytree(a / name, b / name, dirs_exist_ok=True)
            elif (a / name).is_file():
                shutil.copy2(a / name, b / name)
        self.rewrite([b], [(str(self.here / "runtime"), str(self.to / "runtime")), (str(self.here / "config"), str(b)), (str(self.here / "Models"), str(self.to / "Models"))])

        def change(folder: Path, work) -> None:
            file = folder / "settings.json"
            data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
            before = json.dumps(data, indent=2)
            work(data)
            file.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.back.append(lambda: file.write_text(before, encoding="utf-8"))
        change(b, lambda d: (d.update(models_dir="", server_path="", folders=[str(self.to / "Projects")]), d.setdefault("agent", {}).update({"keep.trial": False})))
        change(a, lambda d: (d.update(models_dir=str(self.to / "Models")), d.setdefault("agent", {}).update({"keep.trial": True, "browser.on": False})))
        (b / "home.json").write_text(json.dumps({"chats": str(self.to / "Chats"), "work": str(self.to / "Projects"), "when": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
        home = a / "home.json"
        was = home.read_bytes() if home.is_file() else b"{}"
        home.write_text(json.dumps({"chats": str(self.here / "trials" / "Chats"), "work": str(self.here / "trials" / "Projects"), "when": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
        self.back.append(lambda: home.write_bytes(was))
        for name in ("Chats", "Projects"):
            (self.here / "trials" / name).mkdir(parents=True, exist_ok=True)
        for name in ONLY_HIS:                         # his keys and websites are in his copy only
            if (a / name).is_file():
                self.move(a / name, self.here / "logs" / "make_symphony_before" / f"config_{name}")
        (a / "copy.json").write_text(json.dumps({"workshop": True}), encoding="utf-8")
        self.back.append(lambda: (a / "copy.json").unlink())
        self.say("settings: his in Symphony, the workshop has its own")

    def tidy(self) -> None:
        """All went well: copies of his files do not stay in the workshop."""
        kept = self.here / "logs" / "make_symphony_before"
        if kept.is_dir():
            shutil.move(str(kept), str(self.to / "versions" / "before_the_move"))
        old = self.to / "Chats" / "memory_before.db"
        if old.is_file():
            shutil.move(str(old), str(self.to / "versions" / "before_the_move" / old.name))

    def all(self) -> bool:
        try:
            self.flat()
            self.program()
            self.runtime()
            pairs = self.his()
            self.say(f"folder names changed in {self.rewrite([self.to / 'Chats'], pairs)} files of the app")
            self.database(pairs)
            self.junk()
            self.settings()
        except Exception as exc:
            self.say(f"WENT WRONG: {type(exc).__name__}: {exc}\n```\n{traceback.format_exc()[-1500:]}\n```")
            for undo in reversed(self.back):
                try:
                    undo()
                except OSError as wrong:
                    self.say(f"not put back: {wrong}")
            self.say("everything is as before")
            return False
        self.tidy()
        self.say("done")
        return True


def closed(port: int, seconds: float = 90) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).close()
        except OSError:
            return True
        time.sleep(.5)
    return False


def start(folder: Path, port: int) -> None:
    exe = folder / "python3152" / "pythonw.exe"
    subprocess.Popen([str(exe) if exe.is_file() else sys.executable, str(folder / "start.py"), "--restart", f"--port={port}"], cwd=folder, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def shortcut(folder: Path) -> None:
    """On his desktop: Symphony."""
    if os.name == "nt":
        ps = f"$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\\Symphony.lnk'); $s.TargetPath='{folder / 'Symphony.vbs'}'; $s.WorkingDirectory='{folder}'; $s.Save()"
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60, check=False)


def main() -> None:
    m = Mover(Path.home())
    if not closed(which_copy.YOURS):
        m.say("the app did not close, nothing was done")
        return
    time.sleep(3)
    if not m.all():
        return start(HERE, which_copy.YOURS)          # one copy, as before
    shortcut(m.to)
    start(m.to, which_copy.YOURS)
    time.sleep(20)
    start(HERE, which_copy.WORKSHOP)


if __name__ == "__main__":
    main()
