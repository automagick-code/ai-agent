"""Which new models are worth a try on THIS PC, and in which size (model race, his wish 12-27 23:14 and 23:17). Plain code reckons; the local model may only put the list in order (web/race_run.py).
A mixture of experts may put a part into main memory and stays quick; a dense one has to fit into the card, or it crawls at 2 to 8 words a second."""
from __future__ import annotations

import json
import re
import urllib.parse

from . import gguf_far, hf

MAKERS = ("unsloth", "ggml-org", "bartowski", "lmstudio-community")      # they pack nearly every new model, and pack it properly; asked in this order
ODD = re.compile(r"uncensor|ablit|obliterat|drummer|persona|companion|medgemma|medical|dflash|dspark|eagle|heretic|derestrict|roleplay|\brp\b|nsfw|erotic|lora|adapter|distill|merge|draft|speculat|embed|rerank|guard|vision-only|ocr|tts|asr|audio|image|video|coder-?next-?base|-base\b", re.I)
EXPERTS = re.compile(r"moe|(?:\b|\dB)A\d+(?:\.\d+)?B\b", re.I)
CARD_FREE, RAM_SHARE = 2.0, .4                        # GB of the card for the text it reads and the screen; the share of main memory experts may take
LOW, LOW_BIG = 3.4, 2.8                               # bits for each number: below that a model gets silly; a big one bears a little less
ROUGH = re.compile(r"(?:^|[^A-Z])I?Q1(?:\D|$)", re.I)      # one bit for most numbers: the whole file looks larger than its numbers are good
NEAR = 5                                              # GB above the room on the card within which the head of the file is read
SMALL = 7e9                                           # a model with fewer numbers can not beat those he has: only when he names it
OLD = re.compile(r"(?:^|[^A-Z])Q\d_[01]$", re.I)      # old ways of packing: only when the page has nothing newer
BEST_MOE, BEST_DENSE = 5.7, 6.8                       # more bits than that cost speed and bring next to nothing


def bits(q: dict, params: float) -> float:
    """Bits for each number, by the real size; the name of a quant says little today."""
    if params:
        return q["size"] * 8 / params
    m = re.search(r"(?:^|[^A-Z])I?Q(\d)|(?:BF|F)(16|32)", q["quant"].upper())
    return float(m[1] or m[2]) + .5 if m else 0


TALKS = {"", "text-generation", "image-text-to-text", "any-to-any", "conversational", "text2text-generation"}      # what a page says it is for; the rest makes pictures, films, voices


def is_moe(repo: str, arch: str = "") -> bool:
    return bool(EXPERTS.search(repo.rsplit("/", 1)[-1]) or "moe" in (arch or "").lower())


def has_experts(base: str) -> bool:
    """Many a mixture of experts does not say so in its name (Inkling 2 Mini): its own settings file does."""
    if not hf.REPO_RE.match(base or ""):
        return False
    try:
        with hf._open(f"{hf.BASE}/{base}/raw/main/config.json") as r:
            return bool(re.search(r'"(?:num_experts|num_local_experts|n_routed_experts|num_experts_per_tok|moe_[a-z_]+)"\s*:\s*[1-9]', r.read(300_000).decode("utf-8", "replace")))
    except (ValueError, OSError):                     # behind a click, or no such file
        return False


def others(base: str, not_: str) -> list[str]:
    """Other packings of the same model, the most used first: some squeeze it better, so that it fits after all."""
    if not hf.REPO_RE.match(base or ""):
        return []
    got = _list(filter=f"base_model:quantized:{base}", sort="downloads", limit=25)      # no answer is not "there are none": look_all then counts as not looked at
    return [m["id"] for m in got if m["id"] != not_ and "gguf" in [str(t).lower() for t in m.get("tags") or []] and not ODD.search(m["id"].rsplit("/", 1)[-1])][:10]


def look_all(f: dict, card: float, ram: float, slow: bool, small: bool = False) -> dict:
    """look(), and when it does not fit: has it experts, does another packing fit? f: a line of found()."""
    got = look(f["repo"], card, ram, slow, small)
    base = f.get("base") or ""
    if not got["moe"] and got["params"] > 15e9 and has_experts(base):
        got = look(f["repo"], card, ram, slow, small, True)
    moe = got["moe"]
    if got["quant"] and not got["slow"] or got["params"] < SMALL and small:
        return got
    if got["params"] > 60e9:                          # no packing makes that fit
        return got
    fit, cut = [], None
    for repo in others(base, f["repo"]):
        try:
            other = look(repo, card, ram, False, small, moe)
        except ValueError as exc:
            cut = exc
            continue
        if other["quant"]:
            fit.append(other)
    if not fit and cut and "did not answer" in str(cut):      # nobody knows whether one of them fits: again later
        raise ValueError(str(cut))
    return max(fit, key=lambda x: x["gb"], default=got)      # the least squeezed one that fits


def choose(quants: list[dict], params: float, moe: bool, card: float, ram: float, slow: bool = False) -> tuple[dict | None, str, bool]:
    """(the quant, why in words, crawls). card, ram: GB there are. slow: a dense one that does not fit may be tried for planning."""
    rows = [(q, q["size"] / 1e9, bits(q, params)) for q in quants if not q.get("helper") and q["size"]]
    rows = [r for r in rows if not OLD.search(r[0]["quant"])] or rows
    rows = [r for r in rows if not ROUGH.search(r[0]["quant"])]
    low = LOW_BIG if params > 25e9 else LOW
    rows = [r for r in rows if r[2] >= low]
    if not rows:
        return None, "no usable size on its page", False
    fits, most = max(card - CARD_FREE, 1), max(card - CARD_FREE, 1) + ram * RAM_SHARE
    inside = [r for r in rows if r[1] - r[0].get("aside", 0) / 1e9 <= fits]      # aside: what never goes on the card
    if inside and (not moe or max(r[2] for r in inside) >= 4.3):
        top = [r for r in inside if r[2] <= BEST_DENSE] or [min(inside, key=lambda r: r[2])]
        q, gb, b = max(top, key=lambda r: r[1])
        on = f" ({gb - q['aside'] / 1e9:.1f} GB on it, the rest in main memory)" if q.get("aside") else ""
        return q, f"{gb:.1f} GB, fits into the card as a whole{on} ({b:.1f} bits)", False
    if moe:
        runs = lambda r: r[1] - r[0].get("disk", 0) / 1e9      # noqa: E731  what has to be in memory: not the table that is looked up on the disk
        there = [r for r in rows if runs(r) <= most]
        if there:
            top = [r for r in there if r[2] <= BEST_MOE] or [min(there, key=lambda r: r[2])]
            q, gb, b = max(top, key=runs)
            disk = f", {q['disk'] / 1e9:.1f} GB of it a table that stays on the disk" if q.get("disk") else ""
            return q, f"{gb:.1f} GB{disk}, its experts partly in main memory ({b:.1f} bits)", False
        return None, f"too big: the smallest usable size has {min(map(runs, rows)):.0f} GB, about {most:.0f} GB fit", False
    there = [r for r in rows if r[1] <= most]
    if slow and there:
        q, gb, b = min(there, key=lambda r: (abs(r[2] - 4.5), r[1]))
        return q, f"{gb:.1f} GB, does not fit into the card: slow, only tried for planning ({b:.1f} bits)", True
    return None, f"it has to fit into the card ({fits:.0f} GB) and does not: it would crawl", False


def family(name: str) -> str:
    """unsloth/Qwen4-35B-A3B-GGUF and Qwen/Qwen4-35B-A3B are the same model."""
    return re.sub(r"[-_.](?:gguf|i1|imatrix|qat|it|instruct|chat|bf16|fp16|int4|int8)\b", "", name.rsplit("/", 1)[-1].lower()).strip("-_. ")


def _list(**query) -> list[dict]:
    with hf._open(f"{hf.BASE}/api/models?{urllib.parse.urlencode(query)}") as r:
        got = json.load(r)
    return [m for m in got if isinstance(m, dict) and hf.REPO_RE.match(str(m.get("id") or ""))] if isinstance(got, list) else []


def found(since: str, have: set[str], wish: str = "") -> list[dict]:
    """New models packed by makers that pack properly, the most talked about first. since: "2026-10-01"; have: families he has or had. wish: words he is after; then odd ones count too when he names them."""
    rows, seen = [], set(have)
    asks = [dict(author=a, filter="gguf", sort="trendingScore", limit=40) for a in MAKERS] + [dict(author=a, filter="gguf", sort="downloads", limit=80) for a in MAKERS[:2]] + [dict(filter="gguf", pipeline_tag="text-generation", sort="trendingScore", limit=60)]
    words = [w for w in re.findall(r"[\w.]{3,}", wish.lower())]
    missed = 0
    for ask in asks:
        try:
            got = _list(**ask)
        except ValueError:
            missed += 1
            continue
        for m in got:
            repo, made = m["id"], str(m.get("createdAt") or "")[:10]
            name, fam = repo.rsplit("/", 1)[-1], family(repo)
            base = next((t.split(":")[-1] for t in m.get("tags") or [] if str(t).startswith("base_model:")), "")
            if str(m.get("pipeline_tag") or "") not in TALKS:
                continue
            odd = ODD.search(name)
            if odd and not any(w in name.lower() for w in words) or fam in seen or base and family(base) in seen or made < since:
                continue
            if "author" not in ask and repo.split("/")[0].lower() not in MAKERS and (not base or repo.split("/")[0].lower() != base.split("/")[0].lower()) and not (m.get("downloads") or 0) > 200_000:
                continue
            seen |= {fam, *([family(base)] if base else [])}
            rows.append({"repo": repo, "made": made, "talked": float(m.get("trendingScore") or 0), "downloads": m.get("downloads") or 0, "base": base, "wished": any(w in name.lower() for w in words)})
    if missed == len(asks):
        raise ValueError("Hugging Face did not answer.")
    return sorted(rows, key=lambda r: (-r["wished"], -r["talked"]))


def look(repo: str, card: float, ram: float, slow: bool, small: bool = False, moe: bool = False) -> dict:
    """Everything needed to decide about one model, or why not. small: tiny ones are left out."""
    info = hf.repo_info(repo)
    facts = info["facts"]
    moe = moe or is_moe(repo, facts.get("arch") or "")
    params = float(facts.get("params") or 0)
    if not moe:                                       # a little too large by its file: what of it does the card really get?
        near = [x for x in info["quants"] if not x.get("helper") and 0 < x["size"] / 1e9 - (card - CARD_FREE) <= NEAR and bits(x, params) <= BEST_DENSE]
        for x in sorted(near, key=lambda x: -x["size"])[:5]:
            x["aside"] = gguf_far.of(repo, x)
            if x["size"] - x["aside"] <= (card - CARD_FREE) * 1e9:
                break
    q, why, crawls = choose(info["quants"], params, moe, card, ram, slow)
    if moe and not q and why.startswith("too big"):   # a part of it may be a table for the disk (12-31: Agent-Venus, 26.3 GB, 11.5 of them such a table)
        most = max(card - CARD_FREE, 1) + ram * RAM_SHARE
        for x in [x for x in info["quants"] if not x.get("helper") and x["size"] / 1e9 <= most + 25 and bits(x, params) <= BEST_MOE][:8]:
            x["disk"] = gguf_far.on_disk(repo, x)
        q, why, crawls = choose(info["quants"], params, moe, card, ram, slow)
    if q and small and 0 < params < SMALL:
        q, why = None, f"too small to beat yours ({params / 1e9:.1f} billion numbers)"
    return {"repo": repo, "quant": q["quant"] if q else "", "gb": round(q["size"] / 1e9, 1) if q else 0, "why": why, "slow": crawls, "moe": moe, "params": facts.get("params") or 0, "license": facts.get("license") or ""}
