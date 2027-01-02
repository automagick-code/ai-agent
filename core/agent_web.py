"""Reading web pages, and the plain HTTP that web search uses (see search_chain.py). Public addresses only.

Sites see a normal browser that comes back: same address details, and the cookies they set are kept (config/web_cookies.txt)."""
from __future__ import annotations

import http.client
import http.cookiejar
import threading
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import zlib
from html.parser import HTMLParser
from pathlib import Path

from . import behind, page_shell
from .policy import NotRun

AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Symphony"
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9", "Upgrade-Insecure-Requests": "1"}
_jar = http.cookiejar.MozillaCookieJar()
_jar_lock = threading.Lock()
home: Path | None = None          # the app's folder, set by setup()


def setup(base) -> None:
    """Keeps the cookies in the app's folder from now on."""
    global home
    if base and Path(base) != home:
        home = Path(base)
        _jar.filename = str(home / "config" / "web_cookies.txt")
        try:
            _jar.load(ignore_discard=True)
        except (OSError, http.cookiejar.LoadError):
            pass


def _save_cookies() -> None:
    if _jar.filename:
        with _jar_lock:
            try:
                _jar.save(ignore_discard=True)
            except OSError:
                pass


def check_url(url: str) -> None:
    """Refuses this computer and the home network, so a web page cannot steer the model into them."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Only http and https links can be read.")
    if home:
        from . import site_check                      # also where a page sends on to: not to a website on a warning list
        if (no := site_check.address(home, url, ads=False)):
            raise NotRun(no)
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


def _open(request: urllib.request.Request, timeout: int = 30):
    return urllib.request.build_opener(_Redirect, urllib.request.HTTPCookieProcessor(_jar)).open(request, timeout=timeout)


def _send(url: str, data: bytes | None, headers: dict, timeout: int = 30) -> tuple[str, int]:
    """(text, status). HTTP errors are ValueError with the status and the start of the answer."""
    check_url(url)
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with _open(request, timeout) as response:
            text = response.read(3_000_000).decode(response.headers.get_content_charset() or "utf-8", "replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code}: {exc.read(400).decode('utf-8', 'replace')}") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"could not connect: {exc}") from exc
    finally:
        _save_cookies()
    return text, status


def post(url: str, body: dict, headers: dict) -> tuple[str, int]:
    return _send(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": AGENT, **headers})


def get_json(url: str, headers: dict) -> tuple[str, int]:
    return _send(url, None, {"Accept": "application/json", "User-Agent": AGENT, **headers})


def browse(url: str) -> str:
    """A page as a browser would ask for it."""
    return _send(url, None, dict(BROWSER))[0]


def _get(url: str) -> tuple[str, str]:
    check_url(url)
    request = urllib.request.Request(url, headers=dict(BROWSER))
    try:
        with _open(request) as response:
            kind = response.headers.get_content_type()
            if not (kind.startswith("text/") or kind.endswith(("json", "xml"))):
                raise ValueError(f"That link is a {kind} file, not a page of text.")
            charset = response.headers.get_content_charset() or "utf-8"
            data = unpack(response.read(2_000_000), response.headers.get("Content-Encoding", ""))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"The site returned HTTP {exc.code}") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"Could not read the page: {exc}") from exc
    finally:
        _save_cookies()
    try:
        return data.decode(charset, "replace"), kind
    except LookupError:
        return data.decode("utf-8", "replace"), kind


def unpack(data: bytes, encoding: str = "") -> bytes:
    """Some sites send the page compressed even when not asked to (gzip / deflate). Unpacks it; a kind Python
    cannot read (br, zstd) is an error the model can understand, never scrambled bytes."""
    enc = encoding.lower().strip()
    if data[:2] == b"\x1f\x8b" or enc in ("gzip", "x-gzip"):
        try:
            return zlib.decompress(data, 47)          # 32 + 15: gzip or zlib header, found by itself
        except zlib.error:
            pass
    if enc == "deflate":
        for wbits in (15, -15):
            try:
                return zlib.decompress(data, wbits)
            except zlib.error:
                continue
    if enc and enc not in ("identity", "gzip", "x-gzip", "deflate"):
        raise ValueError(f"The site sent the page packed as {enc}, which this app can't unpack. Try another page.")
    return data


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


pages: dict[str, str] = {}                             # address -> the page as it came, of the last ones read (offers_run.py)
_heard: dict[str, list] = {}                          # address -> the data behind it, of the last pages read (behind.py)


def fetch(url: str, browser: bool = False, data: str = "no") -> str:
    """data: "always" = every page that has scripts is opened in the hidden browser, which listens to the data it loads; "needed" = only one that is not there without scripts; "no"."""
    text, body, kind = load(url, browser, data)
    lies = behind.short(_heard.get(url) or [], how="web_fetch with the same url and number shows one, with text finds the entries with these words") if data != "no" else ""
    return (lies + "\n\nTHE TEXT OF THE PAGE:\n" if lies else "") + (text or "(the page has no text)") + (page_shell.note(body, text) if kind == "text/html" else "")


def look_behind(url: str, args: dict, browser: bool, data: str) -> str:
    """web_fetch with number or text: out of what was heard when this page was read; not read yet, it is now."""
    if url not in _heard:
        load(url, browser, "always" if data != "no" else "no")
    found = _heard.get(url) or []
    if args.get("number") not in (None, ""):
        try:
            return behind.one(found, int(args["number"]), args.get("part"))
        except (TypeError, OverflowError):
            raise ValueError("number: which one of the list, such as 2.") from None
    if not found:
        raise ValueError("Nothing stands behind this page that is not in its text. Read it with web_fetch without text and number.")
    return behind.find(found, str(args["text"]).strip())


def _listened(url: str, text: str, body: str) -> tuple[str, str]:
    """The same page from the hidden browser, with the data behind it. It brings less, or fails: what was there stays."""
    from . import headless_data
    try:
        seen, got = headless_data.page(url, home)
    except ValueError:
        return text, body
    rows = behind.rows(got)
    while len(_heard) >= 12:
        _heard.pop(next(iter(_heard)))
    _heard[url] = rows
    now = to_text(seen)
    return (now, seen) if page_shell.better(body, text, seen, now) or len(now) >= len(text) * .7 else (text, body)


WALL = re.compile(r"security checkpoint|just a moment\.\.\.|checking (?:your|if the) (?:browser|site)|verify(?:ing)? (?:that )?you are (?:a )?human|attention required! \| cloudflare|enable javascript and cookies to continue|are you a robot|unusual traffic from your", re.I)


def load(url: str, browser: bool = False, data: str = "no") -> tuple[str, str, str]:
    """(text, the page as it came, its kind). browser: a page that refuses plain reading, or is built by JavaScript, is opened in the hidden browser instead."""
    try:
        body, kind = _get(url)
    except ValueError as exc:
        if not (browser and re.search(r"HTTP (?:403|429|503)", str(exc))):
            raise
        body, kind = "", "text/html"
    text = to_text(body) if kind == "text/html" else body
    _heard.pop(url, None)
    if browser and kind == "text/html" and data != "no" and (not body or len(text) < 300 or page_shell.shell(body, text) or data == "always" and re.search(r"<script\b", body, re.I)):
        text, body = _listened(url, text, body)
    if browser and kind == "text/html" and url not in _heard and (len(text) < 300 or page_shell.shell(body, text)):
        from . import headless
        try:
            seen = headless.page(url, home)
            if page_shell.better(body, text, seen, now := to_text(seen)):
                text, body = now, seen
        except ValueError:
            if not body:
                raise
    if len(text) < 1500 and WALL.search(text):         # 12-23: "Vercel Security Checkpoint" became a source of an answer
        _heard.pop(url, None)
        raise ValueError("this page only shows a check for robots, not its text. Take another page.")
    while len(pages) >= 6:
        pages.pop(next(iter(pages)))
    pages[url] = body if kind == "text/html" else ""
    return text, body, kind


def search(query: str, opt=None, access=None) -> str:
    """See search_chain.py."""
    from . import search_chain
    return search_chain.search(query, opt, access)
