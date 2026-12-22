"""Deep research, driven by the app:
scout (find the subject's own site and docs) -> question tree -> per question: searches, page choice, reading part by part, claims whose quote
the app checks -> what is missing (at most N extra rounds) -> report from the claims only (report.py).
The model is asked small things (think.py); everything is kept in the claim table (table.py), so a stopped run goes on where it was."""
from __future__ import annotations

import time
import zlib

from .. import live
from . import pages, report, think
from .table import Table

PER_QUESTION, DEPTH, CUT = 6, 4, 3                    # pages per question (with followed links), links in a row, claims under which a question is "thin"


class Stopped(Exception):
    """The user pressed Stop; the table is saved."""


class Run:
    def __init__(self, table: Table, ask, search, read, limits: dict, note=None, deep=None):
        """ask(question, shape, system) the model; deep: the same with time to think. search(words) -> rows. read(url) -> page. note(title, text): a finished stage."""
        self.t, self.d, self._ask, self._deep, self.search, self.read = table, table.d, ask, deep or ask, search, read
        self.limits, self.note = limits, note or (lambda *a: None)
        self.begun, self.before, self.silent = time.monotonic(), table.d["seconds"], 0

    # ---------- small helpers ----------
    def ask(self, question: str, shape: dict, deep: bool = False) -> dict:
        """One question to the model. An answer that was cut off or is no answer: once more, shorter; then the app goes on without."""
        self._alive()
        tries = [(self._deep, question)] if deep and self._deep is not self._ask else []
        for how, words in [*tries, (self._ask, question), (self._ask, question + "\n- Keep it short: only the most important ones.")]:
            try:
                got = how(words, shape, think.SYSTEM)
            except Exception:                         # too long, cut off, no JSON
                self._alive()
                continue
            if isinstance(got, dict) and any(k in got for k in shape["properties"]):
                self.silent = 0
                return got
        self.silent += 1
        if self.silent >= 4:
            raise ValueError("The model did not answer 4 times in a row. What was found so far is kept; say \"continue\" to go on.")
        return {}

    def _alive(self) -> None:
        self.d["seconds"] = int(self.before + time.monotonic() - self.begun)
        if live.stopped():
            self.t.save()
            raise Stopped("stopped by the user")

    def full(self) -> str:
        """Why no more pages may be read, or ""."""
        self._alive()
        if self.t.count_read() >= self.limits["pages"]:
            return f"the limit of {self.limits['pages']} pages was reached"
        return f"the time limit of {self.limits['minutes']} minutes was reached" if self.d["seconds"] >= self.limits["minutes"] * 60 else ""

    def find(self, searches: list[str]) -> list[dict]:
        rows = []
        for words in searches:
            self._alive()
            live.say(f"Deep research: searching \"{words[:70]}\"")
            try:
                rows += [dict(r, place=i) for i, r in enumerate(self.search(words))]
                self.d["searches"] += 1
            except ValueError as exc:
                self.d["search_error"] = str(exc)[:300]
        return pages.rank(rows, self.d["official"], self.d["names"], self.t.opened())

    # ---------- the stages ----------
    def go(self) -> None:
        if self.d["stage"] == "start":
            self.scout()
            self.d["stage"] = "read"
            self.t.save()
        while self.d["stage"] == "read":
            todo = next((q for q in self.d["questions"] if not q["done"]), None)
            why = self.full()
            if todo and not why:
                self.look(todo)
                self.t.save()
                continue
            if why:
                self.d["cut"] = why
            if why or self.d["rounds"] >= self.limits["rounds"] or not self.gaps():
                self.d["stage"] = "write"
            self.t.save()
        if self.d["stage"] == "write":
            self.compare_new()
            report.build(self)
            self.d["stage"] = "done"
            self.d["texts"] = {}
            self.t.save()

    def scout(self) -> None:
        """What is this about, where is its home, what does that site have: the questions are then made from what is really there."""
        live.say("Deep research: finding the official pages")
        got = self.ask(think.subject(self.d["wish"]), think.SUBJECT)
        self.d["subject"] = " ".join(str(got.get("subject") or self.d["wish"]).split())[:150]
        self.d["names"] = [str(n).strip()[:60] for n in got.get("names") or [] if str(n).strip()]
        name = (self.d["names"] or [self.d["subject"]])[0]
        hits = self.find([*(str(s) for s in (got.get("searches") or [])[:3]), f"{name} official documentation"])[:14]
        if not hits:
            raise ValueError("No search gave any result, so nothing can be researched now. " + self.d.get("search_error", ""))
        said = self.ask(think.home(self.d["subject"], hits), think.HOME)
        for n in _numbers(said.get("official"), hits):
            home = pages.home_of(hits[n]["url"])
            if home not in self.d["official"] and home not in _SHARED:
                self.d["official"].append(home)
        first = [hits[n] for n in _numbers(said.get("open"), hits)] or hits[:2]
        seen = []
        for hit in first[:3]:
            page = self.open(hit["url"], scan=True)
            if page:
                seen.append((page["title"], page["text"][:2500]))
                if pages.kind(hit["url"], self.d["official"]) == "official":
                    self.repository(page["links"])
        site, wrong = [p["title"] for p in self.t.unread(most=120)], ""
        for _ in range(2):
            rows = [q for q in self.ask(think.tree(self.d["wish"], seen, site, wrong), think.TREE, deep=True).get("questions") or [] if isinstance(q, dict) and len(str(q.get("question") or "")) > 8]
            wrong = "at least 3 questions are needed" if len(rows) < 3 else "the questions need at least 3 different angles" if len({q.get("angle") for q in rows}) < 3 else ""
            if not wrong:
                break
        for q in rows[:7]:
            self.t.ask(q["question"], q.get("searches") or [], str(q.get("angle") or ""))
        angles = {q["angle"] for q in self.d["questions"]}
        for angle, text, words in (("inside", f"How does {name} work inside, in detail?", "how it works internals"), ("limits", f"What are the limits, problems and criticism of {name}?", "limitations problems")):
            if angle not in angles and len(self.d["questions"]) < 7:       # the two angles a shallow research always lacks
                self.t.ask(text, [f"{name} {words}"], angle)
        self.note(f"Deep research: questions about {self.d['subject']}", "\n".join(f"- {q['text']}" for q in self.d["questions"])
                  + (f"\nOwn pages of the subject: {', '.join(self.d['official'])}" if self.d["official"] else "\nNo official site found."))

    def repository(self, links: list[dict]) -> None:
        """The source repository the official site itself links to: a search shows copies of it (forks) just as gladly."""
        names = {pages.bare(n).replace(" ", "") for n in self.d["names"]}
        homes = [pages.home_of(x["url"]) for x in links]
        mine = [h for h in homes if h.startswith(("github.com/", "gitlab.com/", "codeberg.org/")) and h.count("/") == 2 and pages.bare(h.rsplit("/", 1)[1]).replace(" ", "") in names]
        for home in dict.fromkeys(mine):
            if home not in self.d["official"]:
                self.d["official"].append(home)
        self.t.note_links([x for x in links if pages.home_of(x["url"]) in mine])

    def look(self, q: dict) -> None:
        """One question: search, choose, read, follow links, compare what was found."""
        was, had = self.t.count_read(), len(self.d["claims"])
        hits, own = self.find(q["searches"] or [q["text"]])[:12], self.t.unread(q["text"] + " " + " ".join(q["searches"]), 60)
        shown = {pages.key(h["url"]) for h in hits}
        own = [p for p in own if pages.key(p["url"]) not in shown]
        every = hits + own
        picked = [every[n] for n in _numbers(self.ask(think.pick(q["text"], hits, own), think.PICK).get("open") if every else [], every)][:4] or every[:2]
        if picked and not any(pages.kind(p["url"], self.d["official"]) == "official" for p in picked):
            best = next((p for p in every if pages.kind(p["url"], self.d["official"]) == "official" and pages.words(q["text"]) & pages.words(p.get("title", "") + " " + p.get("text", ""))), None)
            picked = [best, *picked] if best else picked            # never only what others say
        spare = [h for h in hits if h not in picked]
        queue, count = [(p["url"], 1) for p in picked], 0
        while queue and count < PER_QUESTION and not self.full():
            url, depth = queue.pop(0)
            if pages.key(url) in self.t.opened():
                continue
            page = self.open(url, q)
            if not page:
                if spare and not queue:               # a dead link: the next best hit instead
                    queue.append((spare.pop(0)["url"], 1))
                continue
            count += 1
            if depth < DEPTH:
                queue[0:0] = [(u, depth + 1) for u in page["follow"]]
        q["done"] = True
        self.note(f"Deep research, question {q['id']} of {len(self.d['questions'])}: {q['text']}", f"{len(self.d['claims']) - had} checked claims from {self.t.count_read() - was} pages")

    def open(self, url: str, q: dict | None = None, scan: bool = False) -> dict | None:
        """Reads one page. scan: only a look (scout); it is read in full when a question picks it."""
        self._alive()
        live.say(f"Deep research: page {self.t.count_read() + 1}, {pages.host(url)}: {url.rstrip('/').rsplit('/', 1)[-1][:60]}")
        try:
            page = self.read(url)
        except ValueError as exc:
            self.d["pages"][url] = {"ok": False, "why": str(exc)[:200]}
            return None
        self.t.note_links(page["links"])
        if scan:
            self.t.note_links([{"url": url, "title": page["title"]}])
            return page
        lines = lines_of(page["text"])
        twin = next((u for u, have in self.d["texts"].items() if len(lines) > 1 and len(set(lines) & set(have)) >= 0.8 * len(lines)), None)
        if twin:                                      # a copy on another site is no second source
            self.d["pages"][url] = {"ok": False, "why": f"the same text as {twin}"}
            return None
        self.d["texts"][url] = lines
        row = {"ok": True, "url": url, "title": page["title"], "kind": pages.kind(url, self.d["official"]), "date": page["date"], "claims": 0, "dropped": 0, "left_out": 0}
        page["follow"] = self.extract(page, row, q)
        self.d["pages"][url] = row
        self.t.save()
        return page

    def extract(self, page: dict, row: dict, q: dict | None) -> list[str]:
        """The claims of one page. A claim stays only when its quote stands on the page and its figures do too."""
        focus = q["text"] if q else self.d["wish"][:300]
        pieces, row["left_out"] = pages.parts(page["text"], focus + " " + " ".join(q["searches"] if q else []), 6 if row["kind"] != "community" else 3)
        done, want = self.t.opened(), pages.words(focus + " " + " ".join(self.d["names"]))
        links = [x for x in page["links"] if pages.key(x["url"]) not in done and (pages.kind(x["url"], self.d["official"]) != "community" or want & pages.words(x["title"]))]
        links = sorted(links, key=lambda x: -pages.fit(focus, x))[:30]
        ids, follow = {x["id"] for x in self.d["questions"]}, []
        for i, piece in enumerate(pieces):
            got = self.ask(think.extract(focus, self.d["questions"], page["title"], piece, f", part {i + 1} of {len(pieces)}" if len(pieces) > 1 else "", links if i == len(pieces) - 1 else []), think.CLAIMS)
            for c in got.get("claims") or []:
                if not isinstance(c, dict) or len(str(c.get("claim") or "")) < 15:
                    continue
                quote = pages.stands(c.get("quote") or "", piece) or pages.stands(c.get("quote") or "", page["text"])
                if not quote or pages.numbers_missing(str(c["claim"]), page["text"], page["title"]):
                    row["dropped"] += 1
                    self.d["dropped"] += 1
                    continue
                if self.t.add(c["question"] if c.get("question") in ids else (q or self.d["questions"][0])["id"], c["claim"], quote, row):
                    row["claims"] += 1
            for term in got.get("unexplained") or []:
                term = " ".join(str(term).split())[:60]
                if term:
                    self.d["terms"][term.lower()] = self.d["terms"].get(term.lower(), 0) + 1
            if i == len(pieces) - 1:
                follow = [links[n]["url"] for n in _numbers(got.get("follow"), links)][:2]
        return follow

    def compare_new(self) -> None:
        """A page read for one question often answers another: every question that got claims since it was last compared."""
        for q in self.d["questions"]:
            last = max((c["id"] for c in self.t.of(q["id"])), default=0)
            if last > q.get("compared", 0):
                self.compare(q)
                q["compared"] = last

    def compare(self, q: dict) -> None:
        claims = self.t.of(q["id"])[-40:]
        if len({c["url"] for c in claims}) < 2:
            return
        live.say("Deep research: comparing what the sources say")
        got = self.ask(think.compare(q["text"], claims), think.COMPARE)
        mine = {c["id"] for c in claims}
        for pair in got.get("same") or []:
            if isinstance(pair, list) and len(pair) == 2 and set(pair) <= mine:
                self.t.link(*pair)
        for r in got.get("against") or []:
            if isinstance(r, dict) and {r.get("a"), r.get("b")} <= mine:
                self.t.link(r["a"], r["b"], str(r.get("why") or ""))

    def gaps(self) -> bool:
        """What is still missing? New questions, and own pages that must be read. True = there is more to do."""
        self.compare_new()
        live.say("Deep research: looking for what is still missing")
        blocks = []
        for q in self.d["questions"]:
            claims = self.t.of(q["id"])
            flags = ["NOTHING FOUND"] if not claims else [w for w, on in (("THIN", len(claims) < CUT), ("ONLY BY OTHERS", all(c["kind"] == "community" for c in claims)),
                                                                          ("CONTRADICTION", any(c["against"] for c in claims))) if on]
            blocks += [f"Question {q['id']}: {q['text']}" + (f" [{', '.join(flags)}]" if flags else ""), *(f"  - {c['text'][:220]}" for c in claims[:14])]
        said = pages.bare(" ".join(c["text"] for c in self.d["claims"]))
        terms = sorted((t for t in self.d["terms"]), key=lambda t: (-self.d["terms"][t], pages.bare(t) in said))[:15]
        own = self.t.unread(self.d["wish"] + " " + " ".join(terms), 60)
        got = self.ask(think.gaps(self.d["wish"], blocks, terms, own), think.GAPS, deep=True)
        self.d["rounds"] += 1
        new = [x for x in (self.t.ask(r.get("question") or "", r.get("searches") or [], "gap", str(r.get("why") or "")) for r in (got.get("questions") or [])[:4] if isinstance(r, dict)) if x]
        chosen, had, was = [own[n]["url"] for n in _numbers(got.get("open"), own)][:6], len(self.d["claims"]), self.t.count_read()
        for url in chosen:
            if not self.full() and pages.key(url) not in self.t.opened():
                self.open(url, new[0] if len(new) == 1 else None)
        self.note(f"Deep research: what was missing (round {self.d['rounds']})", ("New questions: " + "; ".join(q["text"] for q in new) if new else "No new questions")
                  + (f". {self.t.count_read() - was} more own pages read, {len(self.d['claims']) - had} more claims" if chosen else ""))
        return bool(new) or bool(chosen)


_SHARED = {"arxiv.org", "wikipedia.org", "en.wikipedia.org", "youtube.com", "medium.com", "dev.to", "reddit.com", "stackoverflow.com", "news.ycombinator.com", "pypi.org", "npmjs.com", "github.com/"}


def lines_of(text: str) -> list[int]:
    """The longer lines of a page as numbers, to see that two pages hold the same text."""
    return sorted({zlib.crc32(pages.bare(l).encode()) for l in text.splitlines() if len(l) >= 40})[:400]


def _numbers(said, rows: list) -> list[int]:
    """The model's numbers (from 1) as places in the list; what is not there is left out."""
    return list(dict.fromkeys(n - 1 for n in said or [] if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(rows)))
