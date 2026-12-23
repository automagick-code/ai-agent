"""The web as a source for find.py: search engines, pages, and a quote from the page as proof."""
from __future__ import annotations

import time

from .. import agent_web, search_chain
from ..deepweb import pages

WAIT = 120                                            # seconds the app waits for a search that rests


class Web:
    NAME, AT_ONCE, MORE_ROUNDS = "web", False, 0
    HOW = "Words as typed into a search engine, 2 to 7 of them, with the exact names; the year only for what changes."
    FOUND, ONE = "Pages found:", "Page"
    BEST = "Prefer the makers' own pages, documentation and primary sources; add one by others when experience or criticism helps. Take different sites."
    PROOF = "- quote: 5 to 30 words copied exactly from the page that prove it."
    PROOF_SHAPE = {"quote": {"type": "string"}}
    WORDS = {"title": "Research the web", "about": "Searches the web, reads the pages, and keeps only facts whose words really stand on a page.", "ready": "May the app use the web?", "search": "Searches the web with the next words",
             "resting": "the search engines want a break", "wait": f"Waits up to {WAIT // 60} minutes for the search engines", "pick": "Which of the pages found should be opened?", "open": "Opens the next page",
             "extract": "What stands in this part that helps? The app throws out what is not on the page"}

    USES = {"ready": "The permission check of the Tools page", "search": "Tool: web search. The app calls it and tries one search engine after the other", "wait": "A timer in the app",
            "open": "Tool: read a web page (when the page needs it, through the hidden Brave)", "extract": "One question to the model per piece of the page; then the app looks for the quoted words on the page"}

    class Rest(Exception):
        pass

    def __init__(self, base=None, opt=None, allowed=lambda tool, args: True) -> None:
        self.base, self.opt, self.allowed = base, opt, allowed

    def ready(self) -> str:
        for tool, args in (("web_search", {"query": "x"}), ("web_fetch", {"url": "https://example.com"})):
            if not self.allowed(tool, args):
                return "the settings do not let the app use the web by itself (Tools page, Permissions)"
        if self.base:
            agent_web.setup(self.base)
        return ""

    def about(self) -> str:
        return "the web may be used"

    def overview(self) -> list[str]:
        return []

    def search(self, words: str) -> list[dict]:
        try:
            rows = search_chain.hits(words, self.opt)
        except ValueError as exc:
            raise self.Rest(str(exc)) from exc
        return [{"at": pages.plain(r["url"]), "title": r.get("title") or r["url"], "text": r.get("text") or ""} for r in rows]

    def others(self) -> list[dict]:
        return []

    def wait(self, stopped) -> bool:
        until = search_chain.resting(self.opt) or time.time() + 15
        if until - time.time() > WAIT:
            return False
        while time.time() < until and not stopped():
            time.sleep(1)
        return True

    def why_down(self) -> str:
        until = search_chain.resting(self.opt)
        return "the search engines did not answer" + (f" (they want a break until {time.strftime('%H:%M', time.localtime(until))})" if until else "")

    def open(self, at: str, about: str, most: int = 4) -> dict:
        page = pages.read(at, self.opt is None or self.opt("web.browser") is not False)
        parts, left = pages.parts(page["text"], about, most)
        return {"title": page["title"], "date": page["date"], "parts": parts, "left_out": left}

    def proof(self, fact: dict, part: str, page: dict) -> dict | None:
        quote = pages.stands(fact.get("quote") or "", part)
        if not quote or pages.numbers_missing(str(fact["fact"]), part, page["title"]):
            return None
        return {"quote": quote, "site": pages.host(page["at"])}

    def place(self, f: dict) -> str:
        return f["site"] + (f", {f['date']}" if f.get("date") else "")

    def too_few(self, facts: list[dict], depth: str) -> str:
        return "only one site says so" if depth == "thorough" and len({pages.home_of(f["at"]) for f in facts}) < 2 else ""

    def link(self, at: str) -> str:
        return at
