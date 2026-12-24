"""READING VALUES: what a cell says, as a number or a date. One cell alone is often not clear (1.200 and 03/04/2026 can be read in two ways): the whole column decides, and when the column does not
decide either, the Reader has a doubt, and the result of the count says so. Nothing here ever guesses in silence."""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta

CASH = r"US\$|[€$£¥₹]|EUR|USD|GBP|CHF|SEK|NOK|DKK|PLN|CZK|JPY|INR|CAD|AUD|Fr\."
UNIT = CASH + r"|Euros?|Dollars?|%|°C|°F|[KMGT]i?B|bytes|kWh|Wh|kW|kg|mg|g|lbs?|oz|km|cm|mm|m|mi|ft|l|ml|hours|hrs|h|days?|min|sec|ms|s|pcs|Stk\.?|Stück|t|x"
_BODY = r"\d{1,3}(?:[ \u00a0\u202f'’]\d{3})+(?:[.,]\d+)?|\d[\d.,]*|[.,]\d+"
_NUMBER = re.compile(rf"(?P<open>\()?\s*(?P<a>[-+−–])?\s*(?P<pre>{CASH})?\s*(?P<b>[-+−–])?\s*(?P<body>{_BODY})(?P<cash>(?<=[.,])[-–—]{{1,2}})?(?P<c>[-−])?\s*(?P<suf>{UNIT})?\s*(?P<d>[-−])?\s*(?P<close>\))?")
_ANY = re.compile(UNIT, re.I)
_POWER = re.compile(r"[-+]?(?:\d+\.\d+[eE][-+]?\d+|\d+[eE][-+]\d+)")
_SMALL = {"g", "m", "t", "l", "s", "x", "h"}            # one letter: only as it is written (5 m are metres, 5M are not)


def norm(value) -> str:
    """For comparing: small letters, one space, ü is ü however it was typed."""
    text = " ".join(str(value).split())
    return text.lower() if text.isascii() else unicodedata.normalize("NFKC", text).casefold()


def parts(value) -> tuple[str, bool, str] | None:
    """(the figures as they are written, below zero?, the unit), or None when it is no number."""
    text = str(value or "").strip()
    m = _NUMBER.fullmatch(text)
    if not m:                                         # eur, KG: written small or big
        low = _ANY.sub(lambda x: x[0] if x[0].lower() in _SMALL else next((u for u in ("EUR", "USD", "GBP", "CHF", "kg", "km", "cm", "mm", "KB", "MB", "GB", "TB", "min", "sec", "Stk") if u.lower() == x[0].lower()), x[0]), text)
        m = _NUMBER.fullmatch(low) if low != text else None
    if not m or bool(m["open"]) != bool(m["close"]) or m["pre"] and m["suf"]:
        return None
    body = re.sub(r"[ \u00a0\u202f'’]", "", m["body"])
    minus = sum(bool(m[k]) and m[k] not in "+" for k in "abcd") + bool(m["open"])
    return None if minus > 1 else (body[:-1] if body[-1] in ".," else body, bool(minus), (m["pre"] or m["suf"] or "").replace("Euros", "€").replace("Euro", "€").replace("EUR", "€").replace("US$", "$").replace("USD", "$"))


def style(body: str) -> str:
    """What this one number says about how its column is written: "comma" (12,50), "dot" (12.50), "?," (1,234), "?." (1.234), "" = nothing, "bad" = no number."""
    dots, commas = body.count("."), body.count(",")
    if not dots and not commas:
        return ""
    if dots and commas:
        last = max(body.rfind("."), body.rfind(","))
        other, sign = ("," if body[last] == "." else "."), body[last]
        ok = body.count(sign) == 1 and re.fullmatch(rf"\d{{1,3}}(?:\{other}\d{{2,3}})*\{other}\d{{3}}", body[:last])
        return ("dot" if sign == "." else "comma") if ok else "bad"
    sign = "." if dots else ","
    if max(dots, commas) > 1:
        return ("comma" if sign == "." else "dot") if re.fullmatch(rf"\d{{1,3}}(?:\{sign}\d{{3}})+", body) or sign == "," and re.fullmatch(r"\d{1,2}(?:,\d\d)*,\d{3}", body) else "bad"
    if re.fullmatch(rf"[1-9]\d{{0,2}}\{sign}\d{{3}}", body):
        return "?" + sign
    return "dot" if dots else "comma"


def _value(body: str, comma: bool | None) -> float | None:
    how = style(body)
    if how == "bad":
        return None
    if how in ("?,", "?."):                           # 1,234: thousands, unless the column writes decimals like that. 1.234: the other way round
        how = "comma" if comma else "dot"
    text = body.replace(".", "").replace(",", ".") if how == "comma" else body.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def number(value, comma: bool | None = None) -> float | None:
    """1.234,56 and 1,234.56 and "$ 12.50" and "-3 %" and "12,-". comma: the column writes decimals with a comma."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    got = parts(value)
    if got is None:
        return float(str(value).strip()) if _POWER.fullmatch(str(value or "").strip()) else None
    x = _value(got[0], comma)
    return None if x is None else -x if got[1] else x


# ---------- dates ----------
_MONTHS = {"jan": 1, "ene": 1, "gen": 1, "feb": 2, "fev": 2, "fév": 2, "mar": 3, "mär": 3, "mrz": 3, "mae": 3, "mrt": 3, "apr": 4, "avr": 4, "abr": 4, "may": 5, "mai": 5, "mei": 5, "mag": 5, "jun": 6, "juin": 6, "jul": 7, "juil": 7, "aug": 8, "aou": 8, "aoû": 8, "ago": 8,
           "sep": 9, "set": 9, "oct": 10, "okt": 10, "ott": 10, "nov": 11, "dec": 12, "dez": 12, "déc": 12, "dic": 12}
_FULL = re.compile("january february march april may june july august september october november december januar februar märz maerz mai juni juli oktober dezember janvier février mars avril juin juillet août septembre octobre novembre décembre "
                   "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre sept".replace(" ", "|"), re.I)
_WEEK = r"(?:mon|tue|wed|thu|fri|sat|sun|mo|di|mi|do|fr|sa|so|lun|mar|mer|jeu|ven|sam|dim)[a-z]{0,8}"
_TIME = r"(?:(?:\s*[T,:]\s*|\s+)(?P<h>\d{1,2})[:.](?P<mi>\d\d)(?:[:.](?P<s>\d\d(?:[.,]\d+)?))?\s*(?P<ap>[ap]\.?m\.?)?(?:\s*(?:Uhr|Z|[A-Z]{3,4}|[+-]\d\d:?\d\d))*)?(?:,?\s*\(?" + _WEEK + r"\.?\)?)?"
_WORD = r"(?P<w>[A-Za-zäéûô]{3,10})\.?"
_DATES = [(re.compile(p + _TIME, re.I), order) for p, order in (
    (r"(?P<y>\d{4})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})", "ymd"), (r"(?P<d>\d{1,2})\.\s?(?P<m>\d{1,2})\.\s?(?P<y>\d{4}|\d\d)", "dmy"), (r"(?P<d>\d{1,2})(?P<sep>[/-])(?P<m>\d{1,2})(?P=sep)(?P<y>\d{4}|\d\d)", "?"),
    (rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)?[-./ ]*(?:of )?{_WORD}[-/, ]*(?P<y>\d{{4}}|\d\d)", "word"), (rf"{_WORD}[- ]*(?P<d>\d{{1,2}})(?:st|nd|rd|th)?[-, ]+(?P<y>\d{{4}})", "word"))]
_CTIME = re.compile(rf"{_WORD}\s+(?P<d>\d{{1,2}})\s+(?P<h>\d\d):(?P<mi>\d\d):(?P<s>\d\d)\s+(?:[A-Z]{{3,4}}\s+)?(?P<y>\d{{4}})")


def _month(word: str) -> int:
    low = word.lower()
    return 0 if len(low) > 4 and not _FULL.fullmatch(low) else _MONTHS.get(low[:4]) or _MONTHS.get(low[:3], 0)


def _slash(text: str):
    """(first, second) of 03/04/2026: which of them is the month, the column must say."""
    m = _DATES[2][0].fullmatch(text)
    return (int(m["d"]), int(m["m"])) if m else None


def moment(value, day_first: bool | None = None) -> tuple[datetime, bool] | None:
    """(when, is there a time of day with it?)."""
    text = str(value if value is not None else "").strip()
    if len(text) < 6 or len(text) > 60 or not any(c.isdigit() for c in text):
        return None
    if text[0].isalpha():
        text = re.sub(rf"^{_WEEK}\.?,?\s+(?=\d|[A-Za-z]{{3}})", "", text, count=1, flags=re.I)
    m = order = None
    for pattern, order in _DATES:
        if m := pattern.fullmatch(text):
            break
    m = m or _CTIME.fullmatch(text)
    if not m:
        return None
    g = m.groupdict()
    y, d = int(g["y"]), int(g["d"])
    mo = _month(g["w"]) if g.get("w") else int(g["m"])
    if order == "?" and not g.get("w") and (mo > 12 or d <= 12 and not day_first) or order == "dmy" and mo > 12 >= d:
        d, mo = mo, d
    y += 0 if y > 99 else 2000 if y < 70 else 1900
    h, ap = int(g.get("h") or 0), (g.get("ap") or "").lower()[:1]
    h = h % 12 + (12 if ap == "p" else 0) if ap else h
    try:
        return datetime(y, mo, d, h, int(g.get("mi") or 0)) + timedelta(seconds=float((g.get("s") or "0").replace(",", "."))), g.get("h") is not None
    except (ValueError, OverflowError):
        return None


def day(value, day_first: bool | None = None) -> date | None:
    got = moment(value, day_first)
    return got[0].date() if got else None


def span(value, day_first: bool | None = None) -> tuple[datetime, datetime] | None:
    """From when until before when: a year (2026), a month (2026-12, 12/2026, December 2026), a day, a minute."""
    text = " ".join(str(value or "").split())
    if re.fullmatch(r"(?:19|20)\d\d", text):
        return datetime(int(text), 1, 1), datetime(int(text) + 1, 1, 1)
    m = re.fullmatch(r"(?P<y>\d{4})[-/.](?P<m>\d{1,2})|(?P<m2>\d{1,2})[-/.](?P<y2>\d{4})|(?P<w>[^\W\d_]{3,10})\.?,? (?P<y3>\d{4})", text)
    if m:
        y, mo = int(m["y"] or m["y2"] or m["y3"]), _month(m["w"]) if m["w"] else int(m["m"] or m["m2"])
        return (datetime(y, mo, 1), datetime(y + mo // 12, mo % 12 + 1, 1)) if 1 <= mo <= 12 and 0 < y < 9999 else None
    got = moment(text, day_first)
    if not got:
        return None
    exact = re.search(r"\d:\d\d[:.]\d\d", text)
    return got[0], got[0] + (timedelta(seconds=1) if exact else timedelta(minutes=1) if got[1] else timedelta(days=1))


# ---------- a column ----------
_CLOCK = re.compile(r"([-+]?)(\d{1,3}):([0-5]\d)(?::([0-5]\d))?")
_FAST = {True: re.compile(r"-?\d+(?:,\d{1,2})?"), False: re.compile(r"-?\d+(?:\.\d{1,2})?")}


class Reader:
    """How one column is written, found out from all of its values, and its values read like that. european: what the rest of the list says (a semicolon between the fields, other columns), True, False or None.
    comma, day_first: the other columns prove it."""

    def __init__(self, values, european: bool | None = None, comma: bool | None = None, day_first: bool | None = None) -> None:
        texts = dict.fromkeys(v for v in values if isinstance(v, str) and v.strip())      # in their order: the same list always gets the same words
        numbers, self.units, clocks, odd = Counter(), Counter(), 0, {}
        for v in texts:
            if (m := _CLOCK.fullmatch(v.strip())):
                clocks += 1
            elif got := parts(v):
                how = style(got[0])
                numbers[how] += 1
                odd.setdefault(how, got[0])
                self.units[got[2]] += 1
        self.texts = texts
        self.number_doubt = self.date_doubt = self.written = self.dated = ""      # what is not clear; and what this column proves for the others
        self.clock = clocks > 0 and clocks >= .5 * len(texts) and not numbers
        unclear = odd.get("?.") or odd.get("?,")
        if numbers["comma"] and numbers["dot"]:       # each one by itself; the unclear ones like most of the others
            self.comma = numbers["comma"] > numbers["dot"]
            self.number_doubt = f"its numbers are written in two ways ({odd['comma']} and {odd['dot']})" + (f"; {unclear} was read as {_show(_value(unclear, self.comma))}" if unclear else "")
        elif numbers["comma"] or numbers["dot"]:
            self.comma = bool(numbers["comma"])
            self.written = "comma" if self.comma else "dot"
        else:
            self.comma = bool(european) if comma is None else comma
            if unclear and comma is None:
                self.number_doubt = f"{unclear} can be read in two ways, nothing in the column decides it: it was read as {_show(_value(unclear, self.comma))}, not as {_show(_value(unclear, not self.comma))}"
        pairs = dict.fromkeys(p for v in texts if len(v) < 40 and (p := _slash(v.strip())))
        first, second = any(a > 12 >= b for a, b in pairs), any(b > 12 >= a for a, b in pairs)
        open_ = next((f"{a:02}/{b:02}" for a, b in pairs if a <= 12 and b <= 12 and a != b), "")
        self.day_first = first if first != second else bool(european) if day_first is None else day_first
        self.dated = "" if first == second else "day first" if first else "month first"
        if open_ and first == second and (first or day_first is None):
            self.date_doubt = ("its dates are written in two ways" if first else "nothing in the column says which comes first, the day or the month") + f": {open_} was read as {'day' if self.day_first else 'month'} {int(open_[:2])}, {'month' if self.day_first else 'day'} {int(open_[3:])}"
        self.packed = bool(texts) and all(re.fullmatch(r"(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])", v.strip()) for v in texts)      # 20261224
        self._n: dict = {}
        self._d: dict = {}

    def number(self, value) -> float | None:
        if not isinstance(value, str):
            return number(value)
        if _FAST[self.comma].fullmatch(value):
            return float(value.replace(",", "."))
        if value not in self._n:
            m = _CLOCK.fullmatch(value.strip()) if self.clock else None
            if m:
                x = int(m[2]) + int(m[3]) / 60 + int(m[4] or 0) / 3600
                self._n[value] = -x if m[1] == "-" else x
            else:
                self._n[value] = number(value, self.comma)
        return self._n[value]

    def when(self, value) -> datetime | None:
        if value not in self._d:
            text = str(value).strip()
            packed = self.packed or isinstance(value, int) and not isinstance(value, bool) and 19000101 <= value <= 20991231
            got = moment(f"{text[:4]}-{text[4:6]}-{text[6:]}" if packed and len(text) == 8 else text, self.day_first)
            self._d[value] = got[0] if got else None
        return self._d[value]

    def flip(self) -> "Reader":
        """The same column read the other way: so the result can say what it would be then."""
        other = Reader([], None)
        other.comma, other.day_first, other.clock, other.packed = not self.comma, self.day_first, self.clock, self.packed
        return other


def _show(x) -> str:
    return "nothing" if x is None else f"{x:g}" if abs(x) < 1e6 else str(x)
