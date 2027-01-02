"""THE OFFERS ON A PAGE, without the model (his word 01-01 16:15: "identify, oh, I've looked at all these listings before at a glance"): what repeats on the page and has a link of its own and mostly a price. Gives the link, the title, the price, the condition.
No rule for any single website: a shop, an auction site and a board for deals are all built as a row of like parts. Remembered and compared in offers.py."""
from __future__ import annotations

import re
import urllib.parse
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer", "iframe", "select", "option", "button"}
OLD = re.compile(r"strike|line-through|was-?price|old-?price|list-?price|original|crossed|msrp|regular-price", re.I)
MONEY = re.compile(r"(?:US|C|AU)?[$€£]\s?\d[\d,.]*\d|(?:US|C|AU)?[$€£]\s?\d|\b\d[\d,.]*\s?(?:USD|EUR|GBP|€)(?!\w)", re.I)
NO_PRICE = re.compile(r"^[^$€£\d]{0,14}\b(?:shipping|delivery|postage|off\b|coupon|cash ?back|rebate|/mo|per month|a month)", re.I)
STATES = (("sold", r"\bsold out\b|\bsold\b(?! by)|\bout of stock\b|\bexpired\b|\bended\b|\bno longer available\b"), ("for parts", r"\bfor parts\b|\bnot working\b"), ("refurbished", r"\brefurb\w*|\brenewed\b"), ("open box", r"\bopen[- ]box\b"),
          ("used", r"\bpre-?owned\b|\bused\b|\bsecond[- ]hand\b"), ("new", r"\bbrand new\b|\bnew\b(?! listing)"), ("auction", r"\b\d+ bids?\b|\bbid now\b|\bcurrent bid\b"))
TRACK = re.compile(r"^(?:utm_\w+|_\w+|ref\w*|src|source|hash|itmprp|itmmeta|amdata|epid|campid|fbclid|gclid|tag|sid|s|session\w*|click\w*|tk|pos|position|from|track\w*)$", re.I)
LEAST, MOST = 5, 240


class _Node:
    __slots__ = ("tag", "attrs", "kids", "up")

    def __init__(self, tag: str, attrs: dict, up) -> None:
        self.tag, self.attrs, self.kids, self.up = tag, attrs, [], up


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.top = self.at = _Node("top", {}, None)
        self.deep = self.skip = 0

    def handle_starttag(self, tag, attrs):
        if self.skip:
            self.skip += tag == self.skipped
            return
        if tag in SKIP:
            self.skip, self.skipped = 1, tag
            return
        node = _Node(tag, {k: v or "" for k, v in attrs}, self.at)
        self.at.kids.append(node)
        if tag not in VOID and self.deep < 400:
            self.at, self.deep = node, self.deep + 1

    def handle_startendtag(self, tag, attrs):
        if not self.skip and tag not in SKIP:
            self.at.kids.append(_Node(tag, {k: v or "" for k, v in attrs}, self.at))

    def handle_endtag(self, tag):
        if self.skip:
            self.skip -= tag == self.skipped
            return
        node, n = self.at, 0
        while node.up and node.tag != tag:
            node, n = node.up, n + 1
        if node.up:                                   # an end without a beginning is passed over
            self.at, self.deep = node.up, self.deep - n - 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.at.kids.append(data)


def _walk(node: _Node):
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        todo += [k for k in reversed(n.kids) if isinstance(k, _Node)]


def _words(node: _Node, old: bool = True) -> str:
    """old False: without what is crossed out."""
    out, todo = [], [node]
    while todo:
        n = todo.pop()
        if isinstance(n, str):
            out.append(n)
        elif old or n.tag not in ("s", "del", "strike") and not OLD.search(n.attrs.get("class", "") + n.attrs.get("style", "")):
            todo += reversed(n.kids)
    return " ".join(" ".join(out).split())


def key(link: str) -> str:
    """The same offer by another way in is the same offer: without what only says where the click came from."""
    p = urllib.parse.urlsplit(link)
    path = urllib.parse.unquote(p.path).rstrip("/")
    own = re.search(r"\d{5,}", path) or len(path.rsplit("/", 1)[-1]) > 24
    rest = [] if own else sorted((k, v) for k, v in urllib.parse.parse_qsl(p.query) if not TRACK.match(k))
    if m := re.search(r"/(?:itm|dp|gp/product)/(?:[^/]+/)?([\w-]{8,})", path):      # a name before the number may change
        path = path[:m.start()] + "/" + m[1]
    return f"{(p.hostname or '').lower().removeprefix('www.')}{path}" + ("?" + urllib.parse.urlencode(rest) if rest else "")


def _sign(n: _Node) -> tuple:
    """What makes like parts alike: the tag and the first name of a class without a number in it."""
    return n.tag, next((c for c in n.attrs.get("class", "").split() if not re.search(r"\d", c)), "")


def _price(node: _Node) -> str:
    text = _words(node, False)
    for m in MONEY.finditer(text):
        if not text[:m.start()].rstrip().endswith("+") and not NO_PRICE.match(text[m.end():]) and not re.search(r"\b(?:save|was|list price|reg\.?)\W*$", text[:m.start()], re.I):
            return " ".join(m[0].split())
    return ""


def _offer(node: _Node, base: str) -> dict | None:
    best, title, link = -1, "", ""
    for n in _walk(node):
        if n.tag != "a" or not n.attrs.get("href") or n.attrs["href"].startswith(("#", "javascript:", "mailto:")):
            continue
        said = _words(n) or n.attrs.get("aria-label", "") or n.attrs.get("title", "") or next((i.attrs.get("alt", "") for i in _walk(n) if i.tag == "img"), "")
        said = re.sub(r"(?i)\bopens in a new (?:window|tab)(?: or tab)?\b|^\s*new listing\b", "", said).strip(" -|·")
        head = any(k.tag in ("h1", "h2", "h3", "h4") or k.attrs.get("role") == "heading" for k in _walk(n)) or n.up and n.up.tag in ("h1", "h2", "h3", "h4")
        worth = min(len(said), 120) + (200 if head else 0) - (60 if MONEY.fullmatch(said) or re.fullmatch(r"[\d\W]+(?:comments?|replies|bids?|reviews?|sold)?", said, re.I) else 0)
        try:
            to = urllib.parse.urljoin(base, n.attrs["href"].strip())
        except ValueError:
            continue
        if worth > best and len(said) > 7 and to.startswith("http"):
            best, title, link = worth, said, to
    if not link:
        return None
    text = _words(node)
    about = text.replace(title, " ", 1)
    state = next((name for name, pattern in STATES if re.search(pattern, about, re.I)), "") or next((name for name, pattern in STATES if re.search(pattern, title, re.I)), "")
    return {"key": key(link), "link": link[:900], "title": title[:200], "price": _price(node), "state": state}


def read(html: str, base: str) -> list[dict]:
    """[{key, link, title, price, state}], in their order on the page; [] = this is no list of offers."""
    tree = _Tree()
    try:
        tree.feed(str(html)[:4_000_000])
        tree.close()
    except (ValueError, AssertionError):
        return []
    groups: dict = {}                                 # like parts under like parents: a page may have several blocks of the same kind
    for n in _walk(tree.top):
        kids = [k for k in n.kids if isinstance(k, _Node)]
        if kids:
            for k in kids:
                groups.setdefault((_sign(n), _sign(k)), []).append(k)
    best, most = [], 0
    for rows in groups.values():
        if not LEAST <= len(rows) <= 1500:
            continue
        found, seen = [], set()
        for r in rows[:MOST * 2]:
            o = _offer(r, base)
            if o and o["key"] not in seen:
                seen.add(o["key"])
                found.append(o)
        priced = sum(bool(o["price"]) for o in found)
        if len(found) >= LEAST and priced >= max(3, len(found) * .3):
            worth = priced * 2 + len(found) + sum(len(o["title"]) > 20 for o in found)
            if worth > most:
                best, most = found, worth
    return best[:MOST]
