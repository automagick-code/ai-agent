"""What he wrote in a mail, and what only came along: the quoted mail below his answer, a forwarded one, files. Only the first is his word."""
from __future__ import annotations

import re
from html.parser import HTMLParser

CUT = re.compile(r"^\s*(?:-{2,}\s*(?:Forwarded message|Original Message|Weitergeleitete Nachricht|Urspr\u00fcngliche Nachricht|Message transf\u00e9r\u00e9|Mensaje reenviado)\s*-{2,}|Begin forwarded message:|Anfang der weitergeleiteten Nachricht:|_{20,}"
                 r"|(?:On|Am|Le|El|Il|Op)\s.{5,200}(?:wrote|schrieb|a \u00e9crit|escribi\u00f3|ha scritto|schreef)[^\n]{0,80}:|From:\s.+|Von:\s.+|>.*)\s*$", re.I)
SPLIT = re.compile(r"^(?:On|Am|Le|El|Il|Op)\s.{5,200}$", re.I)      # "On Monday ... <a@b> wrote:" broken over two lines


class _Plain(HTMLParser):
    """HTML as text; what is quoted in it gets a > before each line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out, self.quiet, self.deep = [""], 0, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "script", "head", "title"):
            self.quiet += 1
        quoted = tag == "blockquote" or bool(re.search(r"gmail_quote|moz-cite|yahoo_quoted|divRplyFwdMsg|appendonsend", f"{a.get('class') or ''} {a.get('id') or ''}"))
        if tag not in ("br", "img", "hr", "meta", "link", "input"):
            self.deep.append((tag, quoted))
        if tag in ("p", "div", "br", "tr", "li", "blockquote", "h1", "h2", "h3"):
            self.out.append("")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head", "title"):
            self.quiet = max(0, self.quiet - 1)
        if any(t == tag for t, _q in self.deep):
            while self.deep and self.deep.pop()[0] != tag:
                pass
        if tag in ("p", "div", "blockquote"):
            self.out.append("")

    def handle_data(self, data):
        if not self.quiet:
            if not self.out[-1] and any(q for _t, q in self.deep):
                self.out[-1] = "> "
            self.out[-1] += " ".join(data.split()) + (" " if data[-1:].isspace() else "")


def from_html(html: str) -> str:
    p = _Plain()
    p.feed(html)
    p.close()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(x.rstrip() for x in p.out)).strip()


def split(text: str) -> tuple[str, str]:
    """(his own words, what came along below them). His words end where the first quoted or forwarded line stands: an answer between quoted lines is not read as his."""
    rows = text.replace("\r\n", "\n").split("\n")
    at = next((n for n, r in enumerate(rows) if CUT.match(r) or SPLIT.match(r) and n + 1 < len(rows) and re.search(r"(?:wrote|schrieb|a \u00e9crit|escribi\u00f3|ha scritto|schreef)\s*:\s*$", rows[n + 1], re.I)), len(rows))
    own, rest = rows[:at], rows[at:]
    sign = next((n for n, r in enumerate(own) if r in ("--", "-- ")), len(own))      # his signature is no order
    return "\n".join(own[:sign]).strip(), "\n".join(rest).strip()


def read(msg, most: int) -> tuple[str, str, list, list]:
    """(his words, what came along, [(name, bytes)], what was left out). msg: email.message.EmailMessage."""
    plain, html, files, notes, more = "", "", [], [], []
    for part in msg.walk():
        if part.is_multipart():
            continue
        kind, name = part.get_content_type(), part.get_filename()
        data = part.get_payload(decode=True) or b""
        if kind in ("text/plain", "text/html") and not name and part.get_content_disposition() != "attachment":
            try:
                text = data.decode(part.get_content_charset() or "utf-8", "replace")
            except LookupError:
                text = data.decode("utf-8", "replace")
            if kind == "text/html":
                html = html or text
            elif not plain:
                plain = text
            else:
                more.append(text)
        elif data:
            if len(data) > most:
                notes.append(f"{name or 'A file'} is bigger than you allow, so it was left out.")
            else:
                files.append((name or f"file.{(kind.split('/')[1] or 'bin')[:8]}", data))
    own, rest = split(plain if plain.strip() else from_html(html))
    return own, "\n\n".join(filter(None, [rest, *more])), files, notes
