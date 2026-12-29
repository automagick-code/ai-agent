"""Everything a model's pages say about running it: its own page as it looks when finished (pageread), the raw README behind it, the pages of
the models it is built on (modelparents), and the documentation page about this very model. Each set keeps where it stands; pictures are listed for later."""
from __future__ import annotations

import urllib.parse

from . import hf, modelparents, page_guides, pageread, pagetables

MOST_PAGES = 10


def _same(settings: list[dict]) -> frozenset:
    return frozenset((s["flag"], str(s["value"])) for s in settings)


class Book:
    def __init__(self) -> None:
        self.pages: list[dict] = []
        self.configs: list[dict] = []
        self.pictures: list[dict] = []
        self.says: list[dict] = []
        self.notes: list[str] = []
        self.missed: list[dict] = []                 # [{repo, url, why}]: looked for, not there
        self.parents: dict[str, dict] = {}           # page name -> {level, repo, url, sure, how}: the parent model it belongs to; a page that is not here is the model's own

    def add(self, configs: list[dict], page: str, label: str, url: str, extra: dict | None = None) -> list[dict]:
        """New sets only: one that another set of the same page already contains says nothing new. A picture's sets always stay, marked."""
        new, up = [], self.parents.get(page)
        for c in configs:
            mine = _same(c["settings"])
            if not (extra or {}).get("picture") and any(mine == _same(o["settings"]) or (o["page"] == page and mine < _same(o["settings"]) and c["kind"] == o["kind"]) for o in self.configs if not o.get("picture")):
                continue
            if up:
                c = dict(c, settings=modelparents.carry(c["settings"], up["level"], self.configs, up.get("same") is True))
            c = dict(c, level=up["level"] if up else 0, parent=up, id=max((o["id"] for o in self.configs), default=0) + 1, page=page, label=label, url=url,
                     source=f"{page} ({label}{'' if not up else ', the original' if up.get('same') else ', parent model'})" + (f", under \u201c{c['title']}\u201d" if c["title"] else ""), **(extra or {}))
            self.configs.append(c)
            new.append(c)
        return new


def _name(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return (parts.path.strip("/") if parts.hostname == "huggingface.co" else (parts.hostname or "") + parts.path.rstrip("/"))[:120]


def gather(repo: str, specs: dict, browser=None, url: str = "", readme=None, read=pageread.read, step=lambda text: None, parents: bool = True, tags=None, guide=None, file: str = "") -> Book:
    """browser None: only the raw README files. url: a page the user is looking at, read as well. parents: also the pages of the models it is built on. guide: page_guides.fetch, None = guides are not followed; file: the size he has, "Q4_K_M"."""
    book, texts = Book(), {}
    todo: list[tuple[str, str, str, str]] = []                 # name, label, url, raw text; the nearest first, as a nearer page wins

    def line_up(found: list[dict], level: int = 0) -> None:
        for p in found:
            address = f"{hf.BASE}/{p['repo']}"
            if p["level"] + level:
                book.parents[p["repo"]] = {"level": p["level"] + level, "repo": p["repo"], "url": address, "sure": p["sure"], "how": p["how"], "same": p.get("same") is True and not level}
            if p["missed"] and (browser is None or "login" in p["missed"] or tags or readme is None) and p["level"] + level:
                book.missed.append({"repo": p["repo"], "url": address, "why": modelparents.gone(p["missed"])})
            else:
                todo.append((p["repo"], p["label"], address, p["text"]))

    climbed = modelparents.climb(repo, readme, tags, parents)
    if browser is None and climbed[0]["missed"] and "HTTP 404" not in climbed[0]["missed"]:
        raise ValueError(climbed[0]["missed"])
    line_up(climbed)
    if url and url.rstrip("/") not in {t[2] for t in todo} and urllib.parse.urlsplit(url).hostname:
        todo.insert(1, (_name(url), "the page you had open", url, ""))
    known = {t[2].rstrip("/") for t in todo} | {m["url"] for m in book.missed}
    while todo and len(book.pages) < MOST_PAGES:
        name, label, address, raw = todo.pop(0)
        up = book.parents.get(name)
        live, why = None, "it has no description"
        if browser is not None:
            step(f"Reading {name}")
            try:
                live = read(browser, address, up["repo"] if up else repo)
            except ValueError as exc:
                why = str(exc)
                if raw:
                    book.notes.append(f"{name} could not be opened as a page: {exc} Its text file was read instead.")
        if not live and not raw:
            book.missed.append({"repo": name, "url": address, "why": why})
            continue
        book.pages.append({"repo": name, "label": label, "url": address, "live": bool(live), "parent": up})
        if raw and label != "guide" and (not up or up.get("same")):      # his model, and the original of his file: their guides
            texts[name] = raw
        for text in ([live["text"]] if live else []) + ([raw] if raw else []):
            book.add(pagetables.find(text, specs), name, label, address)
            for s in pagetables.says(text) if not up else []:                  # a parent's draft helper is no help for this file
                if s["line"] not in {o["line"] for o in book.says}:
                    book.says.append(dict(s, page=name, label=label))
        if live:
            book.pictures += [dict(p, page=name, label=label, url=address) for p in live["pictures"]]
            new = [g for g in live["guides"] if g.rstrip("/") not in known]
            base = live.get("base", "")
            if parents and name == repo and not book.parents and hf.REPO_RE.match(base or ""):      # the README could not be had, the page says it too
                line_up(modelparents.climb(base, readme, tags), 1)
                known |= {t[2].rstrip("/") for t in todo}
            if label not in ("guide", "the page you had open"):          # one step away, no further
                known |= {g.rstrip("/") for g in new}
                todo[:0] = [(_name(g), "guide", g, "") for g in new]
                book.parents.update({_name(g): up for g in new} if up else {})
    if guide and texts:
        step("Reading the guides")
        page_guides.add(book, list(texts.values()), list(dict.fromkeys([repo, *texts])), file, specs, pagetables.find, known, guide)
    if todo:
        book.notes.append(f"Not read, it was enough pages: {', '.join(t[0] for t in todo)}.")
    return book
