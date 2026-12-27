"""Everything a model's pages say about running it: its own page as it looks when finished (pageread), the raw README behind it, the page of
the model it was made from, and the documentation page about this very model. Each set keeps where it stands; pictures are listed for later."""
from __future__ import annotations

import urllib.parse

from . import hf, modelpage, pageread, pagetables

MOST_PAGES = 5


def _same(settings: list[dict]) -> frozenset:
    return frozenset((s["flag"], str(s["value"])) for s in settings)


class Book:
    def __init__(self) -> None:
        self.pages: list[dict] = []
        self.configs: list[dict] = []
        self.pictures: list[dict] = []
        self.says: list[dict] = []
        self.notes: list[str] = []

    def add(self, configs: list[dict], page: str, label: str, url: str, extra: dict | None = None) -> list[dict]:
        """New sets only: one that another set of the same page already contains says nothing new. A picture's sets always stay, marked."""
        new = []
        for c in configs:
            mine = _same(c["settings"])
            if not extra and any(mine == _same(o["settings"]) or (o["page"] == page and mine < _same(o["settings"]) and c["kind"] == o["kind"]) for o in self.configs if not o.get("picture")):
                continue
            c = dict(c, id=max((o["id"] for o in self.configs), default=0) + 1, page=page, label=label, url=url,
                     source=f"{page} ({label})" + (f", under \u201c{c['title']}\u201d" if c["title"] else ""), **(extra or {}))
            self.configs.append(c)
            new.append(c)
        return new


def _name(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return (parts.path.strip("/") if parts.hostname == "huggingface.co" else (parts.hostname or "") + parts.path.rstrip("/"))[:120]


def gather(repo: str, specs: dict, browser=None, url: str = "", readme=None, read=pageread.read, step=lambda text: None) -> Book:
    """browser None: only the raw README files. url: a page the user is looking at, read as well."""
    book = Book()
    todo: list[tuple[str, str, str, str]] = []                 # name, label, url, raw text
    try:
        todo = [(p["repo"], p["label"], f"{hf.BASE}/{p['repo']}", p["text"]) for p in modelpage.pages(repo, readme or hf.readme)]
    except (ValueError, OSError):
        if browser is None:
            raise
        todo = [(repo, "community" if "gguf" in repo.lower() else "official", f"{hf.BASE}/{repo}", "")]
    if url and url.rstrip("/") not in {t[2] for t in todo} and urllib.parse.urlsplit(url).hostname:
        todo.insert(1, (_name(url), "the page you had open", url, ""))
    known = {t[2].rstrip("/") for t in todo}
    while todo and len(book.pages) < MOST_PAGES:
        name, label, address, raw = todo.pop(0)
        live = None
        if browser is not None:
            step(f"Reading {name}")
            try:
                live = read(browser, address, repo)
            except ValueError as exc:
                book.notes.append(f"{name} could not be opened as a page: {exc}" + (" Its text file was read instead." if raw else ""))
        if not live and not raw:
            continue
        book.pages.append({"repo": name, "label": label, "url": address, "live": bool(live)})
        for text in ([live["text"]] if live else []) + ([raw] if raw else []):
            book.add(pagetables.find(text, specs), name, label, address)
            for s in pagetables.says(text):
                if s["line"] not in {o["line"] for o in book.says}:
                    book.says.append(dict(s, page=name, label=label))
        if live:
            book.pictures += [dict(p, page=name, label=label, url=address) for p in live["pictures"]]
            new = [g for g in live["guides"] if g.rstrip("/") not in known]
            base = live.get("base", "")
            if name == repo and label == "community" and base and f"{hf.BASE}/{base}" not in known:      # the README could not be had, the page says it too
                known.add(f"{hf.BASE}/{base}")
                todo.append((base, "official", f"{hf.BASE}/{base}", ""))
            if label not in ("guide", "the page you had open"):          # one step away, no further
                known |= {g.rstrip("/") for g in new}
                todo[:0] = [(_name(g), "guide", g, "") for g in new]
    if not book.pages:
        raise ValueError(book.notes[0] if book.notes else "No page could be read.")
    return book
