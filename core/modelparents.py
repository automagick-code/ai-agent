"""Which model a model is built on, from its own page up to the makers' page: many a model comes with hardly any description, and the settings
stand on the page of the model it was made from. This finds those pages, and says which of their settings may be carried over.

The parent comes from Hugging Face's own field (base_model, in the README, the card data or the tags), else from a link in the description near
words such as "based on". Pages are untrusted text: only a model's name is taken from them, and only huggingface.co is asked."""
from __future__ import annotations

import re
from typing import Callable

from . import hf, modelpage

MOST_UP, MOST_PARENTS = 4, 8
SHORT = 3000            # a description this short with one single link: that link is most likely the model it comes from
_LINK = re.compile(r"(?:https?://)?(?:www\.)?(?:huggingface\.co|hf\.co)/([A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*)", re.I)
_NO_MODEL = {"datasets", "spaces", "docs", "blog", "models", "collections", "papers", "organizations", "settings", "api", "posts", "learn", "chat", "tasks", "join", "login", "new"}
_NEAR = re.compile(r"\bbase[ _-]?models?\b|\boriginal\b|\bbased (?:up)?on\b|\bbuil[dt] (?:up)?on\b|\bderived from\b|\bfine-?tun(?:e|ed|ing) (?:of|from|on|version)\b|\bquanti[sz]\w* (?:from|of|version)\b|"
                   r"\bconver(?:ted|sion) (?:from|of)\b|\bmade from\b|\bversion of\b|\babliterat\w+|\bobliterat\w+|\buncensored\b|\bmerged? (?:of|from)\b", re.I)
_NOT = re.compile(r"\bdraft\b|speculative|\bdatasets?\b", re.I)
_PACKED = re.compile(r"gguf|gptq|awq|exl[23]|mlx|imatrix|[-_]fp8\b", re.I)
CARRIED = ("sampling", "context", "template")      # the rest is about a file, its size or its draft helper: that of the parent is another one
_FILES = ("--chat-template-file", "--ctx-size-draft")


def linked(text: str, own: str) -> tuple[list[str], bool]:
    """(models the description links to as the one it is made from, is that sure?)"""
    lines = [x.strip() for x in re.sub(r"\A\s*---\s*\n.*?\n---\s*(?:\n|$)", "", text, flags=re.S).split("\n") if x.strip()]

    def names(line: str) -> list[str]:
        got = (m.rstrip(".").removesuffix(".git") for m in _LINK.findall(line))
        return [n for n in dict.fromkeys(got) if n.split("/")[0].lower() not in _NO_MODEL and n.lower() != own.lower() and not _PACKED.search(n) and hf.REPO_RE.match(n)]

    for i, line in enumerate(lines):
        if not _NEAR.search(line) or _NOT.search(line):
            continue
        got = names(line)
        if not got:                                  # "Merge of:" or a heading, the links stand in the lines below it
            for below in lines[i + 1:i + 9] if line.startswith("#") or line.endswith(":") else []:
                if not names(below):
                    break
                got += names(below)
        if got:
            got = list(dict.fromkeys(got))
            return got, len(got) == 1
    every = list(dict.fromkeys(n for line in lines if not _NOT.search(line) for n in names(line)))
    return (every, False) if len(every) == 1 and len(text) < SHORT else ([], False)


def _raw(own: str, parent: str) -> bool:
    """The untrained-for-chat "-Base" of the same makers: own is their finished model, and how to run it stands on its page."""
    (a, mine), (b, up) = own.lower().split("/"), parent.lower().split("/")
    return a == b and (bool(re.search(r"-base\b|-pretrain", up)) or re.sub(r"-(it|instruct|chat)\b.*", "", mine) == up != mine)


def climb(repo: str, readme: Callable | None = None, tags: Callable | None = None, up: bool = True) -> list[dict]:
    """[{repo, label, text, level, sure, how, missed}], this model first, then its parents, the makers' original last.
    how: "tag" or "link". missed: why a page is not there. A page without a README has the text "" and no missed. up False: only this page."""
    tags = tags or (hf.bases if readme is None else None)
    readme = readme or hf.readme
    out, todo, seen, same = [], [(repo, 0, True, "")], {repo.lower()}, {repo.lower()}      # same: this file and what it was packed from, one and the same model
    while todo:
        name, level, sure, how = todo.pop(0)
        text, missed, base, relation, asked = "", "", [], "", False
        try:
            text = readme(name).replace("\r\n", "\n")
            top = modelpage.front(text)
            base, relation = top["base"], top["relation"]
        except (ValueError, OSError) as exc:
            missed = str(exc)
        if not base and (up or missed) and "did not answer" not in missed and tags:
            try:                                     # it answers for a model without a README too, and knows parents the README does not name
                said = tags(name)
                base, relation, asked = said["base"], relation or said["relation"], True
            except (ValueError, OSError):
                pass
        if missed and asked:
            missed = ""
        found, by, certain = base, "tag", len(base) < 2 and relation != "merge"
        if not found:
            (found, certain), by = linked(text, name), "link"
        packed = "gguf" in name.lower() or relation == "quantized"           # someone else's file of an existing model
        out.append({"repo": name, "label": "community" if packed else "official", "text": text, "level": level, "sure": sure, "how": how, "missed": missed, "same": name.lower() in same})
        if not up or level >= MOST_UP:
            continue
        for parent in found:
            if parent.lower() not in seen and len(seen) <= MOST_PARENTS and not _raw(name, parent):
                seen.add(parent.lower())
                if packed and name.lower() in same and len(found) == 1 and relation in ("", "quantized"):
                    same.add(parent.lower())
                todo.append((parent, level + 1, sure and certain, by))
    return out


def gone(why: str) -> str:
    """Why a page is not there, in his words."""
    return "it is private or needs a login" if "login" in why else "it is not there (anymore)" if "HTTP 404" in why else why


def _same_value(a, b) -> bool:
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return a == b


def carry(settings: list[dict], level: int, nearer: list[dict], same: bool = False) -> list[dict]:
    """The settings of a parent's page as they count for this model: what belongs to the parent's file stays there, and what a nearer page says
    wins. same: it is the page of the original this file was packed from, the same model (12-27 21:12): all of it counts. nearer: the sets found so far. A setting that does not count gets a problem, like every other that is not offered."""
    out = []
    for s in settings:
        s = dict(s)
        if not s["problem"]:
            if not same and (s["group"] not in CARRIED or s["flag"] in _FILES):
                s["problem"] = "belongs to the file of the parent model, not carried over"
            else:
                has = [(c["level"], c["page"], o["value"]) for c in nearer if c["level"] < level and c["kind"] not in ("benchmark", "info") and not c.get("picture")
                       for o in c["settings"] if o["flag"] == s["flag"] and not o["problem"]]
                if has:
                    first = min(has, key=lambda x: x[0])
                    values = list(dict.fromkeys(v for lv, _p, v in has if lv == first[0]))
                    same = any(_same_value(v, s["value"]) for v in values)
                    shown = " or ".join("on" if v is None else str(v) for v in values)
                    s["problem"] = f"{first[1]} says the same" if same else f"{first[1]} says {shown}, and that counts"
                    s["beaten"] = {"page": first[1], "value": shown, "same": same, "own": first[0] == 0}
        out.append(s)
    return out
