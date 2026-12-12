"""Web search (DuckDuckGo, no key needed) and page reading. Public addresses only."""
from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

TAVILY_URL = "https://api.tavily.com/search"       # works without a key, rate limited
SEARCH_URL = "https://html.duckduckgo.com/html/?q="
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LocalAgent"


def check_url(url: str) -> None:
    """Refuses this computer and the home network, so a web page cannot steer the model into them."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Only http and https links can be read.")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443)
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Could not find {parts.hostname}") from exc
    if not all(ipaddress.ip_address(item[4][0].split("%")[0]).is_global for item in found):
        raise ValueError("That address is on this computer or your network, so it is blocked.")


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str) -> tuple[str, str]:
    check_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.build_opener(_Redirect).open(request, timeout=30) as response:
            kind = response.headers.get_content_type()
            if not (kind.startswith("text/") or kind.endswith(("json", "xml"))):
                raise ValueError(f"That link is a {kind} file, not a page of text.")
            charset = response.headers.get_content_charset() or "utf-8"
            data = response.read(2_000_000)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"The site returned HTTP {exc.code}") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"Could not read the page: {exc}") from exc
    try:
        return data.decode(charset, "replace"), kind
    except LookupError:
        return data.decode("utf-8", "replace"), kind


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        elif tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "pre"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


def to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def fetch(url: str) -> str:
    body, kind = _get(url)
    return (to_text(body) if kind == "text/html" else body) or "(the page has no text)"


class _Results(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[dict] = []
        self.field = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "a" and "result__a" in classes:
            link = a.get("href") or ""
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
            self.items.append({"url": query.get("uddg", [link])[0], "title": "", "text": ""})
            self.field = "title"
        elif tag == "a" and "result__snippet" in classes and self.items:
            self.field = "text"

    def handle_endtag(self, tag):
        if tag == "a":
            self.field = ""

    def handle_data(self, data):
        if self.field:
            self.items[-1][self.field] += data


def parse_results(html: str) -> str:
    parser = _Results()
    parser.feed(html)
    return "\n\n".join(f"{i['title'].strip()}\n{i['url']}\n{i['text'].strip()}" for i in parser.items[:8])


def _tavily(query: str) -> str:
    request = urllib.request.Request(
        TAVILY_URL, data=json.dumps({"query": query, "max_results": 5}).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Tavily-Access-Mode": "keyless", "User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            items = json.loads(response.read(2_000_000)).get("results") or []
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code}: {exc.read(300).decode('utf-8', 'replace')}") from exc
    except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
        raise ValueError(str(exc)) from exc
    return "\n\n".join(f"{i.get('title', '')}\n{i.get('url', '')}\n{str(i.get('content', ''))[:400]}" for i in items[:5])


def _duckduckgo(query: str) -> str:
    return parse_results(_get(SEARCH_URL + urllib.parse.quote_plus(query))[0])


def search(query: str) -> str:
    """Tavily first, DuckDuckGo if it fails."""
    problems = []
    for name, source in (("Tavily", _tavily), ("DuckDuckGo", _duckduckgo)):
        try:
            found = source(query)
        except ValueError as exc:
            problems.append(f"{name}: {exc}")
            continue
        if found:
            return found
        problems.append(f"{name}: no results")
    raise ValueError("Search failed. " + " | ".join(problems))
