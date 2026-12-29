"""THE FREE LISTS OF WEBSITES on the net (his word 12-28 22:02: "Is there an automated list it could subscribe to?"): where each stands, how it is fetched and read. What is kept and looked up: site_lists.py.
Looked for on 12-28, only lists that are kept up, need no key and may be used by one person at home. The texts themselves are not part of the app; the app fetches them after his click.
Left out: URLhaus' own file (now behind a login, so its free copy by malware-filter), OISD and StevenBlack (much the same as HaGeZi; he can add their address), EasyList (rules for parts of pages, not websites)."""
from __future__ import annotations

import http.client
import io
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

from . import agent_web, site_rules

RAW, CDN = "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/", "https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/wildcard/"
KINDS = {"rank": "Good: these are the well-known websites, it may go there", "bad": "Blocked: malware, phishing, fraud", "ads": "Blocked: ads and trackers", "good": "Good: it may go there"}
# mb: about what comes over the line; days: how old it may get; least: with fewer names it is broken
FEEDS = [
    {"id": "tranco", "name": "Tranco", "kind": "rank", "about": "The million most visited websites, in their order. Made by universities out of several rankings.", "urls": ["https://tranco-list.eu/top-1m.csv.zip"], "home": "https://tranco-list.eu/", "license": "free to download; built from sources with their own terms, one of them not for business", "mb": 9.7, "days": 30, "least": 400_000},
    {"id": "hagezi", "name": "HaGeZi threat feeds", "kind": "bad", "about": "Malware, phishing, scam and fake shops, put together from many sources.", "urls": [RAW + "tif.medium-onlydomains.txt", CDN + "tif.medium-onlydomains.txt"], "home": "https://github.com/hagezi/dns-blocklists", "license": "GPL-3.0", "mb": 4.6, "days": 1, "least": 50_000},
    {"id": "urlhaus", "name": "URLhaus", "kind": "bad", "about": "Websites that hand out malware, reported by researchers. Well-known websites are taken out of it.", "urls": ["https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-domains.txt", "https://curbengh.github.io/malware-filter/urlhaus-filter-domains.txt"], "home": "https://gitlab.com/malware-filter/urlhaus-filter", "license": "CC0 and MIT", "mb": 0.4, "days": 1, "least": 200},
    {"id": "phishing", "name": "Phishing Army", "kind": "bad", "about": "Pages that pretend to be a bank, a shop or a login.", "urls": ["https://phishing.army/download/phishing_army_blocklist_extended.txt"], "home": "https://phishing.army/", "license": "free for personal use", "mb": 3.2, "days": 1, "least": 10_000},
    {"id": "ads", "name": "HaGeZi ads and trackers", "kind": "ads", "about": "Addresses that only show ads or follow people around.", "urls": [RAW + "light-onlydomains.txt", CDN + "light-onlydomains.txt"], "home": "https://github.com/hagezi/dns-blocklists", "license": "GPL-3.0", "mb": 2.1, "days": 1, "least": 20_000},
    {"id": "popups", "name": "HaGeZi pop-up ads", "kind": "ads", "about": "Pages that jump up by themselves, often with false warnings.", "urls": [RAW + "popupads-onlydomains.txt", CDN + "popupads-onlydomains.txt"], "home": "https://github.com/hagezi/dns-blocklists", "license": "GPL-3.0", "mb": 1.4, "days": 1, "least": 10_000},
]
MOST_BYTES, MOST_TEXT, MOST_NAMES = 60_000_000, 150_000_000, 3_000_000
NAME = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})")
NUMBERS = re.compile(r"[\d.]+(?::\d+)?|[0-9a-f:]*:[0-9a-f:]*:[0-9a-f:]*", re.I)
KNOWN = {"google.com", "microsoft.com", "wikipedia.org", "github.com", "amazon.com", "apple.com", "youtube.com", "yahoo.com", "ebay.com", "paypal.com", "facebook.com", "reddit.com"}      # a warning list that names these is wrong


class Broken(ValueError):
    """What came is no list, or no good one."""


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        address(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def address(url: str) -> str:
    """https and a public address, else ValueError."""
    url = str(url or "").strip()
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("The address of a list begins with https://")
    agent_web.check_url(url)
    return url


def _open(request, timeout: int = 60):                # replaceable for tests
    address(request.full_url)
    return urllib.request.build_opener(_Redirect).open(request, timeout=timeout)


def fetch(urls: list[str], tag: str = "", step=lambda got, size: None) -> tuple[bytes, str] | None:
    """(the file, its tag), None = the same as last time. Goes on to the next address when one does not answer. step(bytes so far, bytes in all) may raise to stop it."""
    last: Exception = ValueError("no address")
    for url in urls:
        try:
            with _open(urllib.request.Request(url, headers={"User-Agent": "Symphony", **({"If-None-Match": tag} if tag else {})})) as r:
                size, out = int(r.headers.get("Content-Length") or 0), bytearray()
                while piece := r.read(262_144):
                    out += piece
                    if len(out) > MOST_BYTES:
                        raise Broken("it is far too big for a list of websites")
                    step(len(out), size)
                if size and len(out) < size:
                    raise Broken("it broke off on the way")
                return bytes(out), str(r.headers.get("ETag") or "")
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and tag:
                return None
            last = ValueError(f"the website answered {exc.code}")
        except (OSError, ValueError, http.client.HTTPException) as exc:
            last = exc
    raise ValueError(str(last)[:200] or "no answer")


def _text(data: bytes) -> str:
    try:
        if data[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                name = next(n for n in z.namelist() if not n.endswith("/"))
                with z.open(name) as f:
                    data = f.read(MOST_TEXT + 1)
        elif data[:2] == b"\x1f\x8b":
            data = zlib.decompressobj(47).decompress(data, MOST_TEXT + 1)
    except (zipfile.BadZipFile, zlib.error, StopIteration, OSError, EOFError, RuntimeError, NotImplementedError) as exc:
        raise Broken("the packed file is damaged") from exc
    if len(data) > MOST_TEXT:
        raise Broken("it is far too big for a list of websites")
    return data.decode("utf-8", "replace")


def _names(line: str) -> list[str] | None:
    """The websites of one line: "a.com", "*.a.com", "0.0.0.0 a.com", "||a.com^". [] = nothing to take, None = not understood."""
    line = re.split(r"(?:^|\s)#", line.strip(), maxsplit=1)[0].strip().lower()      # "a.com##.ad" hides a part of a page, it is no comment and says nothing against a.com
    if not line or line[0] in "!;[":
        return []
    if line.startswith("||"):
        m = re.fullmatch(r"\|\|([^/^$|*]+)\^(?:\$(?:doc|document|all))?", line)
        words = [m[1]] if m else None
    else:
        words = line.split()
        words = words[1:] if len(words) > 1 and NUMBERS.fullmatch(words[0]) else words if len(words) == 1 else None
    if words is None:
        return None
    out = []
    for word in words:
        word = word.removeprefix("*").removeprefix(".").rstrip(".")
        if not word.isascii():
            try:
                word = word.encode("idna").decode("ascii")
            except UnicodeError:
                return None
        if NUMBERS.fullmatch(word) or word in ("localhost", "local", "broadcasthost") or word.startswith("ip6-"):
            continue
        if not NAME.fullmatch(word):
            return None
        out.append(site_rules.entry(word))
    return out


def read(data: bytes, kind: str, least: int = 1) -> list[str]:
    """The names of a list, for a ranking in their order. Broken = nothing that may take the place of a good one."""
    text = _text(data)
    if text.lstrip("\ufeff \r\n\t")[:1] == "<":
        raise Broken("a web page came instead of a list")
    out, odd = {}, 0
    for line in text.lstrip("\ufeff").splitlines():
        if kind == "rank":
            got = _names(line.rsplit(",", 1)[-1])     # "1,google.com", or only the name
        else:
            got = _names(line)
        if got is None:
            odd += 1
        else:
            for name in got:
                out.setdefault(name)
        if len(out) >= (1_000_000 if kind == "rank" else MOST_NAMES):
            break
    if odd > len(out):
        raise Broken("most of its lines are no names of websites")
    if kind in ("bad", "ads"):
        if len(wrong := KNOWN & out.keys()) > 2:
            raise Broken(f"it names websites like {sorted(wrong)[0]}, so something is wrong with it")
        for name in [n for n in out if n in KNOWN or n in site_rules.APART or site_rules._narrow(n)]:      # one bad page under a name that many share is no reason to close all of them
            del out[name]
    if kind == "rank" and not KNOWN & out.keys():
        raise Broken("it is no ranking of websites")
    if len(out) < least:
        raise Broken(f"only {len(out):,} websites are in it")
    return list(out)
