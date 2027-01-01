"""IS THIS THE PAGE, OR ONLY ITS EMPTY FRAME? Many websites send a frame with a menu, and scripts fill in the rest afterwards. Read without a browser, such a page looks read and says nothing (12-31: only pages with under 300 characters counted as empty).
Plain code looks for the signs; agent_web.py then takes the hidden browser, and the ladder (ladder.py) names the next way when that did not help either."""
from __future__ import annotations

import re

MARK = "The text of this page is not here:"            # ladder.py looks for it
NOTE = MARK + " it is put in by scripts after the page has loaded, and reading it without the user's browser brought only its frame. Do not take what stands above for the whole page."
ROOT = re.compile(r"""<(?:(div|main|section)\b[^>]*?\sid\s*=\s*["']?(?:root|app|__next|__nuxt|application|react-root|app-root|main-app)(?=["'\s>])[^>]*>\s*(?:<!--.*?-->\s*)*</\1>|(app-root)\b[^>]*>\s*</app-root>)""", re.I | re.S)
NEEDS = re.compile(r"<noscript[^>]*>(?:(?!</noscript>).){0,1500}?(?:(?:enable|requires?|needs?|turn on|activate)\s+(?:\w+\s+){0,3}javascript|javascript\s+(?:\w+\s+){0,4}(?:enabled|required|disabled))", re.I | re.S)
WAITS = re.compile(r"(?:^|\n)\s*(?:loading|please wait|wird geladen)\b[ .\u2026]*(?:\n|$)", re.I)


def shell(html: str, text: str) -> str:
    """Why this is only the frame of a page, "" = it is a page."""
    if len(text) < 6000 and ROOT.search(html):
        return "its main part is empty"
    if len(text) < 3000 and NEEDS.search(html):
        return "it says that it needs scripts"
    if len(text) < 1500 and WAITS.search(text):
        return "it says that it is loading"
    scripts = sum(len(m) for m in re.findall(r"<script\b.*?</script>", html, re.I | re.S))
    if len(text) < 1500 and len(html) > 40_000 and scripts > len(html) * .6:
        return "it is nearly all scripts"
    return ""


def better(html: str, text: str, seen: str, now: str) -> bool:
    """Is what the hidden browser brought back more of a page than what came first?"""
    return len(now) > len(text) * 1.1 or bool(shell(html, text)) and not shell(seen, now) and len(now) >= len(text) * .5


def note(html: str, text: str) -> str:
    """What stands under a page that is still only a frame."""
    return "\n\n" + NOTE if shell(html, text) else ""
