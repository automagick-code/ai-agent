"""Settings that stand in tables, and what a page says about speculative decoding (MTP, draft models).

A table row (one GPU, one quant, one way of use) or a table column becomes one set of its own, named after its row or column; rows are never
mixed. A cell that is empty, a dash, a question mark or a range gives no value: nothing is guessed."""
from __future__ import annotations

import re

from . import flagcheck, modelpage

NAMES = {**{re.sub("_", " ", k): v for k, v in modelpage.SAMPLING.items()},
         **dict.fromkeys(("n max", "draft n max", "spec draft n max", "draft max", "max draft tokens", "draft tokens", "draft length", "num draft tokens"), "--spec-draft-n-max"),
         **dict.fromkeys(("n min", "draft n min", "spec draft n min", "draft min", "min draft tokens"), "--spec-draft-n-min"),
         **dict.fromkeys(("spec type", "speculative type", "speculative decoding type", "speculative decoding", "draft type"), "--spec-type"),
         **dict.fromkeys(("draft model", "drafter"), "--spec-draft-model"),
         **dict.fromkeys(("n cpu moe", "cpu moe layers", "moe layers on cpu", "moe cpu layers", "ncmoe"), "--n-cpu-moe"),
         **dict.fromkeys(("context", "context size", "context length", "ctx", "ctx size", "num ctx", "max context"), "--ctx-size"),
         **dict.fromkeys(("cache type k", "kv k", "cache k"), "--cache-type-k"), **dict.fromkeys(("cache type v", "kv v", "cache v"), "--cache-type-v"),
         **dict.fromkeys(("kv", "kv type", "kv cache", "kv cache type", "kv quant", "cache type"), "KV"),
         **dict.fromkeys(("ngl", "gpu layers", "n gpu layers"), "--gpu-layers"), **dict.fromkeys(("ubatch", "ubatch size"), "--ubatch-size"),
         **dict.fromkeys(("batch size",), "--batch-size")}
_SPEC = re.compile(r"\bmtp\b|specul|draft|eagle|dflash", re.I)
_NONE = re.compile(r"\b(?:no|without (?:a|any)|not (?:need|require)s? (?:a|any)|n't (?:need|require) (?:a|any))\s+(?:separate |extra |additional |external )*(?:draft|assistant|drafter)(?:er)?(?: model)?\b"
                   r"|\b(?:mtp|draft)[^.\n]{0,40}\b(?:built.?in|included in|baked in|inside th|embedded)|\b(?:built.?in|embedded) (?:mtp|draft)", re.I)
_NEEDS = re.compile(r"\b(?:use|with|download|need|requir|together with|pair)[^.\n]{0,60}\b(?:draft|assistant|drafter) (?:model|gguf|file)|\b(?:mtp-|draft-|eagle|dflash)[\w.-]*\.gguf|\b[\w.-]+-(?:dflash|eagle3?|draft|assistant)[\w.-]*\.gguf", re.I)
_PROSE = re.compile(r"(?:\bn[-_ ]?max|draft[-_ ](?:max|tokens|length))[`*\"')\s]*(?:=|:|to|of|at|is)?[`*\"'\s]*(\d{1,2})\b(?!\s*[-–.]\s*\d)", re.I)
_OTHERS = re.compile(r"(num_speculative_tokens|num_nextn_predict_layers|speculative-num-draft-tokens)[\"'\s:=]+(\d+)", re.I)


def words(cell: str) -> str:
    return " ".join(re.sub(r"\([^)]*\)", " ", re.sub(r"[`*:]", "", cell)).replace("_", " ").replace("-", " ").lower().split())


def flag_of(cell: str, specs: dict) -> str:
    """The flag a table cell names, or ''. Only a cell that is nothing but the name counts."""
    bare = cell.strip("`* :")
    m = re.match(r"(-{1,2}[A-Za-z][\w-]*)(?:\s*[/,].*)?$", bare)
    if m:
        return m[1] if specs.get(flagcheck._norm(m[1])) or flagcheck.renamed(specs, m[1]) else ""
    return NAMES.get(words(cell), "")


def value_of(cell: str, flag: str):
    """(value, as it stands there) or None."""
    bare = cell.strip("`* ")
    if not bare or bare in ("-", "–", "—", "?", "…") or re.match(r"(?i)(n/?a|unreadable|unknown|default|none given)\b", bare):
        return None
    number = re.match(r"(?:[<>~≈]\s*)?(-?\d{1,3}(?:,\d{3})+|-?\d+(?:\.\d+)?)\s?([KkMm]\b)?", bare)
    if number:
        rest = bare[number.end():]
        if bare[0] in "<>~≈" or re.match(r"\s*(?:[-–—/]|to\b|or\b)\s*\d", rest) or "?" in rest:
            return None                              # a range, an estimate
        text = number[1].replace(",", "")
        if number[2]:
            if flag != "--ctx-size" or "." in text:
                return None
            text = str(int(text) * (1024 if number[2] in "Kk" else 1024 * 1024))
        if flag not in ("--spec-type", "--spec-draft-model", "KV"):
            return text, number[0].strip()
    if flag in ("--spec-type", "--spec-draft-model", "KV", "--cache-type-k", "--cache-type-v") or flag.startswith("--"):
        token = re.match(r"[\w.,/-]+", bare)
        if token and (token[0] == bare or flag in ("--spec-type", "KV")):
            return token[0], token[0]
    return None


def _settings(specs: dict, flag: str, cell: str, line: str, number: int) -> list[dict]:
    got = value_of(cell, flag)
    if not got:
        return []
    value, said = got
    if flag == "KV":
        value = value.lower()
        flags = ["--cache-type-k", "--cache-type-v"]
    elif flag == "--spec-type":
        value, flags = "draft-mtp" if value.lower() == "mtp" else value.lower(), [flag]
    else:
        flags = [flag]
    out = []
    for f in flags:
        s = modelpage._setting(specs, f, value, line, number)
        s.setdefault("said", said)
        out.append(s)
    return out


def tables(text: str, specs: dict) -> tuple[list[dict], set[int]]:
    """(sets in the shape of modelpage.find(), the numbers of the lines they used up)."""
    blocks, now = [], None
    for i, line, fence, heading, lead in modelpage._blocks(text.split("\n")):
        if not fence and line.strip().startswith("|"):
            if now is None:
                now = {"heading": heading, "lead": lead, "rows": []}
                blocks.append(now)
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                now["rows"].append((i, line, cells))
        else:
            now = None
    found, used = [], set()
    for b in blocks:
        got = _table(b, specs)
        if got:
            found += got
            used |= {i for i, _l, _c in b["rows"]}
    return found, used


def _table(b: dict, specs: dict) -> list[dict]:
    if len(b["rows"]) < 2:
        return []
    (_n, _line, head), rows, about = b["rows"][0], b["rows"][1:], b["heading"] or b["lead"]
    kind = "benchmark" if modelpage._BENCH.search(about) else "list"
    named, out = [flag_of(c, specs) for c in head], []

    def add(label: str, settings: list, group_kind: str = kind) -> None:
        if settings:
            out.append({"title": ": ".join(x for x in (about, label) if x)[:160] or "table", "kind": group_kind, "settings": settings, "row": label})

    if any(named):                                   # one row = one set
        for n, _l, cells in rows:
            label = ", ".join(c.strip("`* ") for c, f, top_cell in zip(cells, named, head)
                              if c and not f and not re.fullmatch(r"[\d.,%×x ]+", c) and not re.search(r"tok|t/s", top_cell, re.I))
            said = " · ".join(f"{t}: {c}" if t else c for t, c in zip(head, cells) if c)
            add(label, [s for c, f in zip(cells, named) if f for s in _settings(specs, f, c, said, n)])
        return out
    first = [flag_of(cells[0], specs) for _n, _l, cells in rows]
    if sum(map(bool, first)) < 1 or (sum(map(bool, first)) < 2 and words(head[0]) not in ("setting", "parameter", "flag", "option", "name", "argument")):
        return []
    for k in range(1, len(head)):                    # one column = one set
        name = "" if words(head[k]) in ("value", "values", "recommended", "recommended value", "setting", "") else head[k].strip("`* ")
        if re.search(r"(?i)descri|meaning|note|why|what|default|range", name):
            continue
        add(name, [s for (n, _l, cells), f in zip(rows, first) if f and k < len(cells) for s in _settings(specs, f, cells[k], f"{cells[0]}: {cells[k]}", n)])
    return out


def find(text: str, specs: dict) -> list[dict]:
    """Tables first, then everything modelpage.find() sees in the rest."""
    got, used = tables(text, specs)
    rest = "\n".join("" if i in used else line for i, line in enumerate(text.split("\n")))
    return got + _prose(rest, specs) + modelpage.find(rest, specs)


def _prose(text: str, specs: dict) -> list[dict]:
    """"Set n-max to 3" in a sentence about speculative decoding."""
    out = []
    for i, line, fence, heading, lead in modelpage._blocks(text.split("\n")):
        m = None if fence or "--" in line or line.lstrip().startswith("|") else _PROSE.search(line)
        if m and _SPEC.search(heading + " " + line):
            out.append({"title": modelpage._title(heading, lead), "kind": "text", "settings": [modelpage._setting(specs, "--spec-draft-n-max", m[1], line, i)]})
    return out


def says(text: str) -> list[dict]:
    """What the page says about draft models, in its own sentences: [{kind: none | needs | other, line, heading}]."""
    out, seen = [], set()
    for _i, line, _fence, heading, _lead in modelpage._blocks(text.split("\n")):
        for sentence in re.split(r"(?<=[.!?])\s+", line.strip("#-*> ")):
            kind = ("none" if _NONE.search(sentence) else "needs" if _NEEDS.search(sentence) else "other" if _OTHERS.search(sentence) else "")
            if kind and sentence not in seen and _SPEC.search(heading + sentence):
                seen.add(sentence)
                out.append({"kind": kind, "line": sentence[:240], "heading": heading})
    return out[:6]
