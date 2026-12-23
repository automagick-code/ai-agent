"""One web page for deep research: its text in parts, its links, whether it is the subject's own page, and does a quote really stand on it."""
from __future__ import annotations

import difflib
import re
import unicodedata
import urllib.parse
from html.parser import HTMLParser

from .. import agent_web

PART = 9000                                           # characters the model sees at once (about 2500 tokens)
_FILES = re.compile(r"\.(?:png|jpe?g|gif|svg|ico|webp|css|js|zip|gz|exe|msi|mp4|mp3|woff2?|xml|rss)$", re.I)
_DULL = re.compile(r"/(?:login|signin|signup|join|privacy|terms|legal|cookies?|stargazers|forks|watchers|actions|pulls?|security|pulse|network|activity|branches|tags|labels|milestones|sponsors)(?:/|$)|[?&](?:share|replytocom|tab)=", re.I)
_PRIMARY = re.compile(r"(?:^|\.)(?:arxiv\.org|doi\.org|aclanthology\.org|openreview\.net|acm\.org|ieee\.org|nature\.com|who\.int|europa\.eu)$|\.gov(?:\.\w\w)?$|\.edu$")
_WEAK = re.compile(r"(?:^|\.)(?:medium\.com|pinterest\.\w+|quora\.com|slideshare\.net|facebook\.com|tiktok\.com|scribd\.com)$")
_DATE = re.compile(r"""(?:article:(?:modified|published)_time|dateModified|datePublished|datetime)["']?\s*(?:content=|[:=])?\s*["']?(20\d\d-\d\d-\d\d)""", re.I)
_SAID = re.compile(r"\b(?:updated|published|last modified)\b[^\n]{0,20}?((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? \d{1,2},? 20\d\d|20\d\d-\d\d-\d\d)", re.I)


def host(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")


def key(url: str) -> str:
    """The same page under slightly different addresses has the same key."""
    p = urllib.parse.urlsplit(url.strip())
    path = re.sub(r"/(?:index\.html?)?$|\.html?$", "", p.path)
    query = "&".join(x for x in p.query.split("&") if x and not re.match(r"utm_|ref=|source=|fbclid|gclid", x))
    return host(url) + path.lower() + (f"?{query}" if query else "")


def plain(url: str) -> str:
    """The address where the text itself is: a file on GitHub without the page around it."""
    hit = re.match(r"https?://(?:www\.)?github\.com/([^/]+/[^/]+)/blob/(.+?)(?:[?#].*)?$", url)
    return f"https://raw.githubusercontent.com/{hit[1]}/{hit[2]}" if hit else url.split("#")[0]


def home_of(url: str) -> str:
    """What counts as "the same official place": a site, or one repository on GitHub."""
    h, bits = host(url), [x for x in urllib.parse.urlsplit(url).path.split("/") if x]
    if h in ("github.com", "raw.githubusercontent.com", "gitlab.com", "codeberg.org"):
        return ("github.com" if "github" in h else h) + "/" + "/".join(bits[:2]).lower()
    return h


def kind(url: str, official: list[str]) -> str:
    home = home_of(url)
    if home in official or any("/" not in o and home.endswith("." + o) for o in official):
        return "official"
    return "primary" if _PRIMARY.search(host(url)) else "community"


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows, self.now, self.title, self.in_title = [], None, "", False

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.now = [dict(attrs).get("href") or "", ""]
        self.in_title = tag == "title" and not self.title

    def handle_endtag(self, tag):
        if tag == "a" and self.now:
            self.rows.append(self.now)
            self.now = None
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.now:
            self.now[1] += data
        if self.in_title:
            self.title += data


def _links(url: str, rows) -> list[dict]:
    out, seen = [], {key(url)}
    raw = host(url) == "raw.githubusercontent.com"
    for href, words in rows:
        if raw and href.startswith("/"):
            continue                                  # meant for the site the file is part of, not for this address
        try:
            full = urllib.parse.urljoin(url, href.strip()).split("#")[0]
            parts = urllib.parse.urlsplit(full)
        except ValueError:
            continue
        words = " ".join(words.split())[:90]
        if parts.scheme not in ("http", "https") or not parts.hostname or len(words) < 3 or _FILES.search(parts.path) or _DULL.search(full) or key(full) in seen:
            continue
        seen.add(key(full))
        out.append({"url": full, "title": words})
    return out


def read(url: str, browser: bool = False) -> dict:
    """{"title", "text", "links", "date"}. ValueError when it cannot be read or holds no text."""
    text, body, what = agent_web.load(plain(url), browser)
    if len(text.strip()) < 80:
        raise ValueError("the page has no text")
    title, rows = "", re.findall(r"(?<!!)\[([^\]\n]{3,90})\]\(([^)\s]+)\)", body) if what != "text/html" else []
    rows = [(href, words) for words, href in rows]
    if what == "text/html":
        parser = _Links()
        try:
            parser.feed(body)
        except (ValueError, AssertionError):
            pass
        title, rows = " ".join(parser.title.split()), parser.rows
    if not title:
        found = re.search(r"^(?:title:|#)\s*(.+)$", text, re.M)
        title = found[1].strip() if found else url.rstrip("/").rsplit("/", 1)[-1]
    date = _DATE.search(body) or _SAID.search(text)
    posted = re.search(r"/(20\d\d)[/-](\d\d)[/-](\d\d)\b", url)
    return {"title": title[:140], "text": text, "links": _links(url, rows), "date": date[1] if date else "-".join(posted.groups()) if posted else ""}


def fit(about: str, row: dict) -> int:
    """How well a page's title and address fit some words; "repo map" fits "Repository map" and repomap.html."""
    have = re.sub(r"\W", " ", (row.get("title") or "") + " " + row["url"].split("//", 1)[-1].partition("/")[2]).lower().split()
    return sum(1 for w in words(about) if any(h[:4] == w[:4] for h in have))


def words(text: str) -> set[str]:
    return {w[:7] for w in re.findall(r"[a-z0-9][a-z0-9_+-]{2,}", str(text).lower())} - {"the", "and", "for", "how", "what", "does", "with", "are", "from", "which", "that", "this", "why", "when", "into", "its"}


def parts(text: str, about: str, most: int) -> tuple[list[str], int]:
    """(the parts to read, how many were left out). A very long page: its start and the parts that speak most of the question."""
    rows, now = [], ""
    for line in text.splitlines():
        while len(line) > PART:                       # one endless line
            rows, line = rows + [now + line[:PART]] if now.strip() else rows + [line[:PART]], line[PART:]
            now = ""
        if len(now) + len(line) > PART:
            rows.append(now)
            now = ""
        now += line + "\n"
    if now.strip():
        rows.append(now)
    if len(rows) <= most:
        return rows, 0
    want = words(about)
    best = sorted(range(1, len(rows)), key=lambda i: -sum(rows[i].lower().count(w) for w in want))[:most - 1]
    return [rows[i] for i in sorted([0, *best])], len(rows) - most


def bare(text: str) -> str:
    """Only the words: quotes, dashes, line ends and markup do not matter."""
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", str(text)).lower().replace("_", " ")))


def stands(quote: str, text: str) -> str:
    """The quote as it really stands on the page, or "". Tolerates other quote marks, spaces, markup, "..." in the middle and a slip or two:
    then the page's own sentence is returned."""
    page = f" {bare(text)} "
    bits = [bare(b) for b in re.split(r"\.{3,}|\u2026|\[\.*\]", str(quote)) if bare(b)]
    if not bits or len(bare(quote)) < 12 or max(len(b.split()) for b in bits) < 3:
        return ""
    at = 0
    for bit in bits:
        found = page.find(f" {bit} ", at)
        if found < 0 or (at and found - at > 1500):
            break
        at = found + len(bit)
    else:
        return " ".join(str(quote).split())
    want = bare(quote).split()
    if len(want) < 6:
        return ""
    best, score = "", 0.0
    for sentence in re.split(r"(?<=[.!?:])\s+|\n", text):
        have = bare(sentence).split()
        if len(set(want) & set(have)) < len(set(want)) * 0.7:
            continue
        near = difflib.SequenceMatcher(None, want, have, autojunk=False).ratio()
        if near > score and set(re.findall(r"\d+", " ".join(want))) <= set(re.findall(r"\d+", " ".join(have))):
            best, score = sentence, near
    return " ".join(best.split())[:400] if score >= 0.8 else ""


def numbers_missing(claim: str, *where: str) -> list[str]:
    """Figures in a claim that stand nowhere in the given texts (1,024 = 1024, 1k = 1000)."""
    def figures(text):
        out = set()
        text = re.sub(r"(?<=\d),(?=\d\d(?!\d))", ".", str(text))       # 879,99 as it is written in Europe (12-22 loops: a right price was thrown out)
        for n, k in re.findall(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(k\b)?", str(text), re.I):
            n = n.replace(",", "").rstrip(".")
            out |= {n, str(int(float(n) * 1000))} if k else {n}
        return out
    claim = re.sub(r"(?<=\d),(?=\d\d(?!\d))", ".", str(claim))
    have = set().union(*(figures(w) | set(re.findall(r"\d+(?:\.\d+)?", str(w))) for w in where))
    return sorted(n for n in set(re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", claim)) if n.replace(",", "").rstrip(".") not in have)


def rank(rows: list[dict], official: list[str], names: list[str], opened: set[str]) -> list[dict]:
    """Search hits of several searches: one row per page, the subject's own pages and primary sources first; found by several searches counts."""
    best: dict[str, dict] = {}
    for row in rows:
        k = key(row["url"])
        if k in opened or _FILES.search(urllib.parse.urlsplit(row["url"]).path):
            continue
        old = best.setdefault(k, dict(row, times=0, place=row.get("place", 9)))
        old["times"] += 1
        old["place"] = min(old["place"], row.get("place", 9))
        old["text"] = old.get("text") or row.get("text", "")
    for row in best.values():
        what, h, low = kind(row["url"], official), host(row["url"]), row["url"].lower()
        row["kind"] = what
        row["score"] = (6 if what == "official" else 3 if what == "primary" else 0) + 1.5 * row["times"] - 0.4 * row["place"] - (3 if _WEAK.search(h) else 0) \
            + (2 if re.search(r"^docs?\.|/docs?/|readthedocs|/wiki/|/blob/|/issues/", h + low) else 0) + (2 if any(len(n) > 2 and re.sub(r"\W", "", n.lower()) in h for n in names) else 0)
    return sorted(best.values(), key=lambda r: -r["score"])
