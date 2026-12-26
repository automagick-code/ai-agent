"""A pretend release service and pretend programs for the updates (tests/test_updates.py). Each program is a small shell script around tests/fake_speed.py, so it loads and answers."""
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HELP = HERE.parent / "catalog" / "llama-help.txt"


def server(tag: str, folder: Path, without: str = "", names: tuple = (), crash: bool = False, dead: bool = False) -> str:
    """The text of a pretend llama-server. without: a flag its help does not list. names: (old, new) = a flag with another name. crash: it ends while the model loads. dead: it does not start at all."""
    text = HELP.read_text(encoding="utf-8")
    if without:                                       # the flag's line and what belongs to it
        text, n = re.subn(rf"(?m)^(?:-\w+,\s*)*[^\n]*{re.escape(without)}[ ,][^\n]*\n(?: {{40}}[^\n]*\n)*", "", text)
        assert n, without
    if names:
        assert names[0] in text, names
        text = text.replace(*names)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"help-{tag}.txt").write_text(text, encoding="utf-8")
    first = "exit 9" if dead else f'case "$1" in --version) echo "version: {tag} (pretend)"; exit 0;; esac'
    ends = 'case " $* " in *" --model "*) echo "error: failed to load model"; exit 3;; esac' if crash else ""
    return f'#!/bin/sh\n{first}\n{ends}\nFAKE_CARD={folder / "card.json"} FAKE_HELP={folder / f"help-{tag}.txt"} exec {sys.executable} {HERE / "fake_speed.py"} "$@"\n'


def whisper(flags: str = "-m -f -nt -np -l -t") -> str:
    return f'#!/bin/sh\ncase "$1" in --help) echo "usage: {flags}" >&2; exit 0;; esac\necho "hello"\n'


def zipped(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


class Site:
    """Stands in for llama_builds._get. releases: {repo: [(tag, when, {file name: bytes})]}."""

    def __init__(self) -> None:
        self.releases, self.asked, self.down, self.wrong, self.half = {}, [], False, False, False

    def put(self, repo: str, tag: str, files: dict, when: str = "2026-12-26T10:00:00Z") -> None:
        self.releases.setdefault(repo, []).insert(0, (tag, when, files))

    def __call__(self, url, headers=None):
        self.asked.append(url)
        if self.down:
            raise OSError("no net")
        if "api.github.com" in url:
            repo = url.split("/repos/")[1].split("/releases")[0]
            return io.BytesIO(json.dumps([{"tag_name": tag, "published_at": when, "html_url": "page", "prerelease": True, "assets": [
                {"name": n, "size": len(b), "browser_download_url": f"https://github.com/{repo}/{tag}/{n}", "digest": "sha256:" + ("0" * 64 if self.wrong else hashlib.sha256(b).hexdigest())} for n, b in files.items()]}
                for tag, when, files in self.releases.get(repo, [])]).encode())
        body = next(b for rows in self.releases.values() for tag, _w, files in rows for n, b in files.items() if url.endswith(f"/{tag}/{n}"))
        return io.BytesIO(body[:len(body) // 2] if self.half else body)
