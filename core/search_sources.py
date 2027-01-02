"""Every place a web search can come from. Each takes (query, key) and returns [{"url", "title", "text"}].

Free services first (clean answers), then plain result pages of search engines, read in a generic way: every link on the page,
minus the engine's own links and ads. Errors are ValueError; Blocked means "too many requests / prove you are human"."""
from __future__ import annotations

import base64
import json
import re
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser

from . import agent_web, headless

SESSION = uuid.uuid4().hex           # Parallel's free tier counts per session; random, never saved
APP = "local-agent"


class Blocked(ValueError):
    """The site said: too many requests, or wants proof of a human."""


_BLOCK_WORDS = re.compile(r"rate.?limit|too many requests|quota|\b429\b|captcha|unusual traffic|are you a robot|not a robot|verify you are (?:a )?human|anomaly|"
                          r"automated (?:queries|requests)|access denied|\b403\b|bots use|made by a human|complete the (?:following )?challenge|select all squares|"
                          r"javascript is required to complete", re.I)


def _rows(items, url="url", title="title", text=("content", "snippet", "description")) -> list[dict]:
    out = []
    for item in items or []:
        if not isinstance(item, dict) or not item.get(url):
            continue
        body = next((item[k] for k in text if item.get(k)), "")
        body = " ".join(body) if isinstance(body, list) else str(body)
        out.append({"url": str(item[url]), "title": str(item.get(title) or ""), "text": body})
    return out


def _post(url: str, body: dict, headers: dict | None = None) -> str:
    text, _status = agent_web.post(url, body, headers or {})
    return text


def _mcp(url: str, tool: str, arguments: dict) -> str:
    """A tool of a public MCP server (Exa, Parallel), plain JSON or server-sent events."""
    raw = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}},
                {"Accept": "application/json, text/event-stream"})
    stripped = raw.strip()
    for piece in ([stripped] if stripped.startswith("{") else []) + [x[5:].strip() for x in re.split(r"\r\n|\r|\n", raw) if x.startswith("data:")]:
        try:
            data = json.loads(piece)
        except ValueError:
            continue
        if data.get("error"):
            message = str(data["error"].get("message") or data["error"])
            raise (Blocked if _BLOCK_WORDS.search(message) else ValueError)(message[:300])
        result = data.get("result") or {}
        texts = [c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict)]
        if result.get("isError"):
            message = " ".join(texts)[:300] or "the tool failed"
            raise (Blocked if _BLOCK_WORDS.search(message) else ValueError)(message)
        if any(texts):
            return "\n".join(t for t in texts if t)
    raise ValueError("an answer the app does not understand")


# ---------- free services ----------
def tavily(query: str, key: str = "") -> list[dict]:
    headers = {"Authorization": f"Bearer {key}"} if key else {"X-Tavily-Access-Mode": "keyless"}
    return _rows(json.loads(_post("https://api.tavily.com/search", {"query": query, "max_results": 6}, headers)).get("results"))


def exa(query: str, key: str = "") -> list[dict]:
    text, out = _mcp("https://mcp.exa.ai/mcp", "web_search_exa", {"query": query, "numResults": 6}), []
    for block in re.split(r"\n-{3,}\n", text):
        found = {k.lower(): v.strip() for k, v in re.findall(r"^(Title|URL):(.*)$", block, re.M)}
        if found.get("url"):
            rest = re.sub(r"^(?:Title|URL|Published|Author|Highlights|Text):.*$", "", block, flags=re.M)
            out.append({"url": found["url"], "title": found.get("title", ""), "text": " ".join(rest.split())[:500]})
    return out or _links_in_text(text)


def parallel(query: str, key: str = "") -> list[dict]:
    text = _mcp("https://search.parallel.ai/mcp", "web_search", {"objective": query, "search_queries": [query], "session_id": SESSION})
    try:
        return _rows(json.loads(text).get("results"), text=("excerpts", "content"))
    except (ValueError, AttributeError):
        return _links_in_text(text)


def keenable(query: str, key: str = "") -> list[dict]:
    data = json.loads(_post("https://api.keenable.ai/v1/search/public", {"query": query, "max_results": 6}, {"X-Keenable-Title": APP}))
    return _rows(data.get("results"))


def firecrawl(query: str, key: str = "") -> list[dict]:
    data = json.loads(_post("https://api.firecrawl.dev/v2/search", {"query": query, "limit": 6}))
    inner = data.get("data")
    return _rows(inner if isinstance(inner, list) else (inner or {}).get("web") or data.get("results"), text=("description", "snippet", "markdown"))


def brave_api(query: str, key: str = "") -> list[dict]:
    text, _s = agent_web.get_json(f"https://api.search.brave.com/res/v1/web/search?count=8&q={urllib.parse.quote_plus(query)}", {"X-Subscription-Token": key})
    return _rows((json.loads(text).get("web") or {}).get("results"))


def _links_in_text(text: str) -> list[dict]:
    return [{"url": u.rstrip(".,)"), "title": "", "text": ""} for u in dict.fromkeys(re.findall(r"https?://[^\s\"'<>)\]]+", text))][:8]


# ---------- plain result pages ----------
ENGINES = {          # name: (address, the engine's own sites)
    "Brave Search": ("https://search.brave.com/search?source=web&q=", ("brave.com", "brave.app", "bravesoftware.com")),
    "DuckDuckGo": ("https://lite.duckduckgo.com/lite/?q=", ("duckduckgo.com", "duck.com", "duck.ai")),
    "Mojeek": ("https://www.mojeek.com/search?q=", ("mojeek.com", "mojeek.co.uk")),
    "Bing": ("https://www.bing.com/search?setlang=en&q=", ("bing.com", "microsoft.com", "msn.com", "live.com", "bing.net", "microsofttranslator.com")),
}
_ADS = re.compile(r"aclk|ad_domain|ad_provider|/y\.js|doubleclick|googleadservices|googlesyndication|adservice|/ads?[/?]|[?&]ad[=_]|utm_source=bing.*ads|clickserve", re.I)
_NAV = re.compile(r"^(?:cached|similar|more|next|previous|images?|videos?|news|maps|settings|feedback|privacy|terms|help|sign in|log in|all|shopping|\d+|›|»)$", re.I)


def unwrap(link: str) -> str:
    """The real address behind an engine's redirect link."""
    if link.startswith("//"):
        link = "https:" + link
    parts = urllib.parse.urlsplit(link)
    query = urllib.parse.parse_qs(parts.query)
    for key in ("uddg", "url", "u", "q", "r"):
        value = (query.get(key) or [""])[0]
        if value.startswith("a1"):                   # Bing: "a1" + base64 of the address
            try:
                value = base64.urlsafe_b64decode(value[2:] + "=" * (-len(value[2:]) % 4)).decode("utf-8", "replace")
            except ValueError:
                continue
        if value.startswith(("http://", "https://")):
            return value
    return link


def _own(host: str, own: tuple) -> bool:
    host = host.lower().split(":")[0]
    return any(host == o or host.endswith("." + o) for o in own)


class _Links(HTMLParser):
    """Every outside link with its words, and the text that follows it until the next one."""
    SKIP = {"script", "style", "noscript", "svg", "head", "template", "button", "select", "nav", "footer", "header", "form"}

    def __init__(self, own: tuple):
        super().__init__(convert_charrefs=True)
        self.own, self.items, self.depth, self.in_link, self.text, self.mute = own, [], 0, None, [], False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
            return
        if tag != "a" or self.depth:
            return
        href = dict(attrs).get("href") or ""
        url = unwrap(href)
        parts = urllib.parse.urlsplit(url)
        if not _ADS.search(href) and parts.scheme in ("http", "https") and parts.hostname and not _own(parts.hostname, self.own) and not _ADS.search(url):
            self.in_link, self.mute = {"url": url.split("#")[0], "title": "", "text": ""}, False
        elif href and not href.startswith("#"):
            self.mute = True          # an ad or the engine's own link: its words belong to no result

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        elif tag == "a" and self.in_link is not None:
            link, self.in_link = self.in_link, None
            if len(link["title"].strip()) >= 4 and not _NAV.match(link["title"].strip()):
                self.items.append(link)

    def handle_data(self, data):
        if self.depth:
            return
        if self.in_link is not None:
            self.in_link["title"] += data
        elif self.items and not self.mute and len(self.items[-1]["text"]) < 400:
            self.items[-1]["text"] += " " + data


_JS = r'"((?:[^"\\]|\\.)*)"'
_FIELD = {k: re.compile(r'(?:"%s"|\b%s)\s*:\s*' % (k, k) + _JS) for k in ("title", "url", "description", "snippet", "netloc", "path")}
_SKIP_FILES = re.compile(r"\.(?:png|jpe?g|gif|svg|ico|webp|woff2?|css|js|wasm|json|xml)(?:$|\?)", re.I)


def _js(text: str) -> str:
    try:
        text = json.loads(f'"{text}"')
    except ValueError:
        pass
    return " ".join(re.sub(r"<[^>]+>", "", text).split())


def _from_data(html: str, own: tuple) -> list[dict]:
    """Pages that hide the addresses in their links (Brave Search) still carry them in their data:
    real addresses next to a title, or the site and path of each result."""
    out = []
    for match in _FIELD["url"].finditer(html):
        start = html.rfind("{", max(0, match.start() - 1500), match.start())
        end = re.compile(r"\}\s*,\s*\{\s*(?:\"?title\"?|\"?type\"?)\s*:").search(html, match.end(), match.end() + 3000)
        chunk = html[start if start >= 0 else match.start():end.start() if end else match.end() + 1500]
        found = {k: (m[1] if (m := f.search(chunk)) else "") for k, f in _FIELD.items()}
        url = _js(match[1])
        if not url.startswith(("http://", "https://")) and found["netloc"]:
            path = _js(found["path"]).replace("›", "/")
            parts = [p.strip() for p in path.split("/") if p.strip()]
            if "…" in path or "..." in path or any(re.search(r"\s|'", p) for p in parts):
                continue                              # cut short, or a title shown in place of the path: the address would be a guess
            url = "https://" + _js(found["netloc"]) + "/" + "/".join(parts)
        parts = urllib.parse.urlsplit(url)
        if not found["title"] or parts.scheme not in ("http", "https") or not parts.hostname or _own(parts.hostname, own) or _SKIP_FILES.search(parts.path) or _ADS.search(url):
            continue
        out.append({"url": url, "title": _js(found["title"]), "text": _js(found["description"] or found["snippet"])[:350]})
    return out


def read_page(html: str, own: tuple) -> list[dict]:
    parser = _Links(own)
    parser.feed(html)
    out, seen = [], {}
    for item in parser.items + (_from_data(html, own) if len(parser.items) < 3 else []):
        key, title = item["url"].rstrip("/").lower(), " ".join(item["title"].split())
        if key in seen:                               # the same result linked twice: keep the better title (not just its address)
            old = seen[key]
            if re.search(r"https?://|›", old["title"]) and not re.search(r"https?://|›", title):
                old["title"] = title
            if not old["text"]:
                old["text"] = " ".join(item["text"].split())[:350]
            continue
        seen[key] = {"url": item["url"], "title": title, "text": " ".join(item["text"].split())[:350]}
        out.append(seen[key])
    if not out and _BLOCK_WORDS.search(agent_web.to_text(html)[:3000]):
        raise Blocked("the page asks to prove you are human")
    return out[:8]


def engine(name: str):
    address, own = ENGINES[name]

    def search(query: str, key: str = "") -> list[dict]:
        return read_page(agent_web.browse(address + urllib.parse.quote_plus(query)), own)
    return search


def hidden_browser(base, visible: bool = False):
    """Brave Search, opened in a Brave (or Edge / Chrome) of the app's own, hidden or in a window he can see."""
    address, own = ENGINES["Brave Search"]

    def search(query: str, key: str = "") -> list[dict]:
        return read_page((headless.seen if visible else headless.page)(address + urllib.parse.quote_plus(query), base), own)
    return search


def his_browser(access):
    """Brave Search in the browser he uses every day, in a tab of the app's own that stays behind (core/reading.py). A check for humans there ends it: it rests like a place with too many requests."""
    address, own = ENGINES["Brave Search"]

    def search(query: str, key: str = "") -> list[dict]:
        from . import reading
        try:
            return read_page(reading.source(access, address + urllib.parse.quote_plus(query)), own)
        except reading.Wall as exc:
            raise Blocked("it asks whether a human is there") from exc
    return search


def own(url: str):
    """A place he added: a SearXNG of his own (its plain address), or any search page (an address with {q} where the words go)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("Write the whole address: https://searx.example.com for a SearXNG, or https://example.com/search?q={q} for a search page.")

    def search(query: str, key: str = "") -> list[dict]:
        words = urllib.parse.quote_plus(query)
        if "{q}" in url:
            return read_page(agent_web.browse(url.replace("{q}", words)), (parts.hostname,))
        ask = urllib.request.Request(f"{url.rstrip('/')}/search?q={words}&format=json", headers={"Accept": "application/json", "User-Agent": "Symphony"})
        try:
            with urllib.request.urlopen(ask, timeout=25) as r:
                return _rows(json.loads(r.read(3_000_000)).get("results"))
        except OSError as exc:
            raise ValueError(f"{parts.hostname}: {exc}") from exc
    return search
