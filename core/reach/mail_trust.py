"""IS THIS MAIL FROM HIM? The address in "From" is only text: anybody can write his address there. So three things have to be right, and all of them are looked at here:
1. From names one address, and it is his.
2. His provider's own mail server has checked the mail and says so in the line "Authentication-Results": DMARC passed for that domain, or a DKIM signature of that very domain. Only the topmost of these lines counts, and only when it carries the name of the server
   that was learned when he sent the code (a forger can write such lines himself, but they then stand further down or carry another name).
3. His secret word stands in it, or it answers a mail the agent sent him (with a number in it nobody can guess)."""
from __future__ import annotations

import re
from email.utils import getaddresses, parseaddr

TAG = re.compile(r"<symphony\.([0-9a-f]{24,64})@[^<>\s]+>")


def _bare(text: str) -> str:
    """Without what stands in quotes or brackets: a sender can have a say in those parts."""
    text = re.sub(r'"(?:\\.|[^"\\])*"', '""', " ".join(str(text).split()))
    while (less := re.sub(r"\((?:\\.|[^()\\])*\)", " ", text)) != text:
        text = less
    return text


def results(msg) -> tuple[str, list[str]]:
    """(name of the server that checked, its findings) of the topmost line."""
    lines = msg.get_all("Authentication-Results") or []
    if not lines:
        return "", []
    first, *rest = _bare(lines[0]).split(";")
    name = (first.split() or [""])[0].lower()
    return "" if "=" in name else name, [r.strip().lower() for r in rest]


def _same(domain: str, signer: str) -> bool:
    """The signature of example.com counts for mail.example.com, never one of "com" alone."""
    signer = signer.strip(". ").rpartition("@")[2]
    return "." in signer and (domain == signer or domain.endswith("." + signer) and signer not in TWO)


TWO = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.nz", "co.jp", "com.br", "co.in", "co.za", "com.mx", "com.tr", "co.kr", "com.cn"}      # many owners below them


def passed(msg, domain: str, server: str = "") -> tuple[bool, str]:
    """Did the mail server find that it really comes from this domain? server "" = not known yet (while the code is looked at)."""
    by, found = results(msg)
    if not by:
        return False, "the mail server says nothing about whether the sender is real"
    if server and by != server:
        return False, f"the check was signed by {by[:60]}, not by your provider ({server})"
    if any(re.match(r"dmarc\s*=\s*(?:fail|permerror)\b", r) for r in found):
        return False, "the address of the sender is forged (dmarc fail)"
    for r in found:
        about = re.search(r"\bheader\.from\s*=\s*(\S+)", r)
        if re.match(r"dmarc\s*=\s*pass\b", r) and about and about[1].strip(". ").rpartition("@")[2] == domain:
            return True, by
        signer = re.search(r"\bheader\.(?:d|i)\s*=\s*(\S+)", r)
        if re.match(r"dkim\s*=\s*pass\b", r) and signer and _same(domain, signer[1]):
            return True, by
    return False, "the mail server could not confirm that it comes from that address"


def sender(msg) -> str:
    """The one address in From, "" when there is none or more than one."""
    lines = msg.get_all("From") or []
    found = [a.strip().lower() for _n, a in getaddresses([str(x) for x in lines]) if "@" in a]
    return found[0] if len(lines) == 1 and len(found) == 1 and parseaddr(str(lines[0]))[1].strip().lower() == found[0] else ""


def has_word(text: str, word: str) -> bool:
    return bool(word) and bool(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I))


def without(text: str, word: str) -> str:
    return re.sub(rf"[ \t]*(?<!\w){re.escape(word)}(?!\w)[ \t]*", " ", text, flags=re.I).strip() if word else text


def tags(msg) -> list[str]:
    """The numbers of the agent's mails that this one answers, the nearest first."""
    out = []
    for name in ("In-Reply-To", "References"):
        out += reversed(TAG.findall(" ".join(str(x) for x in msg.get_all(name) or [])))
    return list(dict.fromkeys(out))


def his(msg, address: str) -> str:
    """Before anything else is looked at: "" = the From line is his, else why not."""
    who = sender(msg)
    return "" if who and who == address.strip().lower() else "the sender is not your address"
