"""PATHS AFTER A MOVE: a backup made in one folder and put back in another (another user name, another drive). Full paths in settings, plans, undo lists and the database are turned into the new places. Running text is left alone: only a line that BEGINS with an old place counts."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .backup_parts import CHATS, UNDO, fits

LEAVE = ("chats.json", "chats_old", "transcripts", "thinking", "prompts", "maps", "pictures")      # his and the model's words


def _flat(text: str) -> str:
    return text.replace("\\", "/").rstrip("/")


class Moved:
    """old, new: what backup_parts.places said there and says here."""

    def __init__(self, old: dict, new: dict) -> None:
        self.pairs, self.any = [], False
        app, chats = _flat(old.get("app") or ""), _flat(old.get("chats") or "")
        self.one = bool(app) and chats.lower() == f"{app}/config".lower()      # his chats stood in the settings folder: the name says where each thing goes now
        self.chats = new["chats"]
        for key in ("chats", "work", "app"):
            a, b = _flat(old.get(key) or ""), new.get(key) or ""
            if len(a) > 2 and b and not (key == "chats" and self.one):
                self.pairs.append((a, b))
                self.any |= a != _flat(b)
        if self.one:
            self.pairs.append((chats, str(Path(new["app"]) / "config")))
            self.any |= chats != _flat(new["chats"])
        self.pairs.sort(key=lambda p: -len(p[0]))
        self.ends = "\\" if "\\" in new["app"] else "/"

    def line(self, text: str) -> str:
        flat = text.replace("\\", "/")
        windows = "\\" in text or flat[1:2] == ":"
        for old, new in self.pairs:
            same = flat[:len(old)].lower() == old.lower() if windows else flat.startswith(old)
            if same and flat[len(old):len(old) + 1] in ("", "/"):
                rest = flat[len(old):].strip("/")
                if self.one and old.lower().endswith("/config") and rest and fits(rest.split("/")[0], (*CHATS, *UNDO)):
                    new = self.chats
                back = "/" in text and "\\" not in text and self.ends == "\\"      # it was written with /, so it stays like that
                out = new + (self.ends + rest.replace("/", self.ends) if rest else "")
                return out.replace("\\", "/") if back else out
        return text

    def text(self, text: str) -> str:
        return "\n".join(self.line(x) for x in text.split("\n")) if "/" in text or "\\" in text else text

    def data(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.data(v) for v in value]
        if isinstance(value, dict):
            return {self.text(k): self.data(v) for k, v in value.items()}
        return value

    def file(self, path) -> None:
        try:
            old = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except ValueError:                            # not ours to judge
            return
        if (new := self.data(old)) != old:
            Path(path).write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")

    def database(self, path) -> None:
        with closing(sqlite3.connect(path)) as c, c:
            for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name != 'tool_calls'").fetchall():
                quoted = lambda n: '"' + n.replace('"', '""') + '"'      # noqa: E731
                for column in [r[1] for r in c.execute(f"PRAGMA table_info({quoted(table)})")]:
                    for row, value in c.execute(f"SELECT rowid, {quoted(column)} FROM {quoted(table)} WHERE typeof({quoted(column)}) = 'text'").fetchall():
                        if (new := self._cell(value)) != value:
                            c.execute(f"UPDATE {quoted(table)} SET {quoted(column)}=? WHERE rowid=?", (new, row))

    def _cell(self, value: str) -> str:
        if value[:1] in "[{":
            try:
                old = json.loads(value)
            except ValueError:
                return value
            return value if (new := self.data(old)) == old else json.dumps(new, ensure_ascii=False)
        return self.text(value)

    def folder(self, top, leave=LEAVE) -> None:
        """Every .json below, and databases."""
        for name in os.listdir(top):
            if fits(name, leave):
                continue
            path = Path(top) / name
            if path.is_dir():
                self.folder(path, ())
            elif name.endswith(".json"):
                self.file(path)
            elif name.endswith(".db"):
                self.database(path)
