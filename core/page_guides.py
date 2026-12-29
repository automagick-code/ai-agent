"""GUIDES LINKED ON A MODEL'S PAGE (n-gram, MTP, how to run it): followed one step, at most three, text only. Where: huggingface.co, the documentation of its makers, and llama.cpp on GitHub; nowhere else, also not by a redirect.
What they say is data of strangers: numbers and flags are taken out by plain code (core/pagetables.py). For each it is noted for which model, which file and of which day it counts. What is not clearly about THIS model is shown, but not offered as a setting (web/api_modelpage.py)."""
from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from . import agent_web, pageread, race_pick

MOST, SIZE, SECONDS = 3, 600_000, 20
_LINK = re.compile(r"\[([^\]\n]{0,200})\]\((https?://[^\s)]+)[^)]*\)|<a\b[^>]*href=[\"'](https?://[^\"']+)[\"'][^>]*>(.{0,200}?)</a>|(?<![(\"'=])(https?://[^\s<>)\"'\]]+)", re.I | re.S)
_ABOUT = ((4, r"n-?gram|\bmtp\b|specul|draft|lookup"), (3, r"how.?to.?run|run.?locally|\bguide|llama.?server|llama\.cpp"), (2, r"settings?|parameters?|recommend|usage|tutorial|quick.?start"))
_QUANT = re.compile(r"\b(?:UD-)?I?Q\d(?:_[A-Z0-9]+)+\b", re.I)
_MODEL = re.compile(r"\b[A-Za-z][\w.]*(?:-[\w.]+)*-(?:E?\d+(?:\.\d+)?[Bb]|A\d+B)(?:-A\d+B)?\b")


def allowed(url: str, makers: set[str]) -> bool:
    """makers: the first names of the model and of the one it is built on ("unsloth", "Qwen")."""
    parts = urllib.parse.urlsplit(url)
    host, path = (parts.hostname or "").lower(), parts.path.lower()
    if parts.scheme != "https" or parts.username or parts.port not in (None, 443):
        return False
    if host == "huggingface.co":
        return bool(re.match(r"/(?:blog|docs|learn)/.+", path) or re.match(r"/[\w.-]+/[\w.-]+/(?:blob|raw)/[^/]+/.+\.md$", path) or re.match(r"/[\w.-]+/[\w.-]+/discussions/\d+$", path))
    if host in ("github.com", "raw.githubusercontent.com"):
        return bool(re.match(r"/(?:ggml-org|ggerganov)/llama\.cpp/", path)) and (host != "github.com" or bool(re.match(r"/[^/]+/[^/]+/(?:(?:blob|raw)/.+\.md$|(?:pull|discussions|issues)/\d+$)", path)))
    names = {re.sub(r"(?:ai|labs?|org)$", "", re.sub(r"[^a-z0-9]", "", m.lower())) for m in makers}
    own = any(len(n) >= 4 and re.search(rf"(?:^|\.){re.escape(n)}(?:ai|labs?|-ai)?\.(?:[a-z]{{2,6}}|readthedocs\.io|github\.io)$", host) for n in names)
    return own and (host.startswith("docs.") or host.endswith(".readthedocs.io") or bool(re.search(r"/(?:docs?|guides?|blog|documentation)(?:/|$)", path)))


def links(text: str, makers: set[str], known: set[str]) -> list[str]:
    """The guides a description links to, the most promising first."""
    found: dict[str, int] = {}
    for m in _LINK.finditer(text):
        url = (m[2] or m[3] or m[5]).split("#")[0].rstrip("/.,;:")
        said = f"{m[1] or m[4] or ''} {text[max(0, m.start() - 80):m.start()] if m[5] else ''} {urllib.parse.urlsplit(url).path}"
        score = max((n for n, rx in _ABOUT if re.search(rx, said, re.I)), default=0)
        if score and url.rstrip("/") not in known and allowed(url, makers):
            found[url] = max(found.get(url, 0), score)
    return sorted(found, key=lambda u: -found[u])[:MOST]


class _Marks(HTMLParser):
    """A web page as the plain text the finders read: headings with #, commands in fences, tables with |."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "button", "head"}

    def __init__(self) -> None:
        super().__init__()
        self.out, self.skip, self.pre = [], 0, False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "pre":
            self.pre = True
            self.out.append("\n```\n")
        elif re.fullmatch(r"h[1-6]", tag):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("p", "div", "br", "li", "tr") and not (tag == "div" and self.pre):
            self.out.append("\n" + ("| " if tag == "tr" else ""))
        elif tag == "code" and not self.pre:
            self.out.append("`")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag == "pre":
            self.pre = False
            self.out.append("\n```\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag == "code" and not self.pre:
            self.out.append("`")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def plain(html: str) -> str:
    p = _Marks()
    p.feed(html)
    return "\n".join(x.strip() if x.strip().startswith("|") else x.rstrip() for x in "".join(p.out).split("\n"))


def fetch(url: str, makers: set[str]) -> dict:
    """{"text", "date"}. ValueError when it is no text, too large, or somewhere else."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed(newurl, makers):
                raise ValueError("it leads to another website")
            agent_web.check_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    raw = re.sub(r"^https://github\.com/([^/]+/[^/]+)/(?:blob|raw)/", r"https://raw.githubusercontent.com/\1/", url)
    raw = re.sub(r"^(https://huggingface\.co/[^/]+/[^/]+)/blob/", r"\1/raw/", raw)
    if not allowed(raw, makers):
        raise ValueError("not a place guides are read from")
    agent_web.check_url(raw)
    try:
        with urllib.request.build_opener(Stay).open(urllib.request.Request(raw, headers={"User-Agent": "local-agent", "Accept": "text/html, text/markdown, text/plain", "Accept-Encoding": "identity"}), timeout=SECONDS) as r:
            kind, date = r.headers.get_content_type(), str(r.headers.get("Last-Modified") or "")
            if not kind.startswith("text/"):
                raise ValueError("it is no text")
            data = r.read(SIZE + 1)
    except urllib.error.URLError as exc:
        raise ValueError(f"it did not answer ({getattr(exc, 'code', '') or exc.reason})") from exc
    except (OSError, UnicodeError) as exc:
        raise ValueError("it did not answer") from exc
    if len(data) > SIZE:
        raise ValueError("it is too large")
    text = data.decode("utf-8", "replace")
    said = re.search(r"(?:dateModified|article:modified_time|<time[^>]*datetime)[^0-9]{1,40}(20\d\d-\d\d-\d\d)", text)
    got = re.search(r"(\d{1,2}) (\w{3}) (20\d\d)", date)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    day = said[1] if said else f"{got[3]}-{months.index(got[2]) + 1:02}-{int(got[1]):02}" if got and got[2] in months else ""
    return {"text": plain(text) if kind == "text/html" else text, "date": day}


def counts(config: dict, page: str, url: str, repos: list[str], file: str, date: str) -> dict:
    """{"clear", "why", "date"}: is this set about his model and his file? repos: his model and the one it packs; file: "Q4_K_M"."""
    near = " ".join([config["title"], *(s["line"] for s in config["settings"])])
    top = " ".join([urllib.parse.urlsplit(url).path, *re.findall(r"(?m)^#{1,2} (.+)$", page)[:1]])
    flat = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())      # noqa: E731
    mine, wide = {flat(race_pick.family(r)) for r in repos}, {pageread.family(r) for r in repos} - {""}
    others = [m for m in _MODEL.findall(near) if not any(x in flat(m) or flat(race_pick.family(m)) in x for x in mine)]
    sizes = {q.upper().removeprefix("UD-") for q in _QUANT.findall(near)}
    want = file.upper().removeprefix("UD-")
    if others:
        clear, why = False, f"it is about {others[0]}"
    elif sizes and want not in sizes:
        clear, why = False, f"it is about the file {sorted(sizes)[0]}, yours is {file}"
    elif any(x in flat(near + " " + top) for x in mine):
        clear, why = True, f"it names {race_pick.family(repos[-1])}"
    elif any(re.search(rf"{x}(?![0-9])", flat(top)) for x in wide):
        clear, why = True, "the page is about this family of models"
    else:
        clear, why = False, "it does not say for which model it counts"
    return {"clear": clear, "why": why, "date": date}


def add(book, texts: list[str], repos: list[str], file: str, specs: dict, find, known: set[str], get=fetch) -> None:
    """The guides behind these descriptions go into the book (core/pagebook.py). find: core/pagetables.find."""
    makers = {r.split("/")[0] for r in repos}
    for url in links("\n\n".join(texts), makers, known):
        name = urllib.parse.urlsplit(url).netloc.replace("huggingface.co", "") + urllib.parse.urlsplit(url).path
        name = name.strip("/")[:120]
        try:
            got = get(url, makers)
        except ValueError as exc:
            book.missed.append({"repo": name, "url": url, "why": str(exc)})
            continue
        book.pages.append({"repo": name, "label": "guide", "url": url, "live": False, "parent": None})
        for c in find(got["text"], specs)[:12]:
            if c["kind"] != "info":
                book.add([c], name, "guide", url, {"guide": counts(c, got["text"], url, repos, file, got["date"])})
