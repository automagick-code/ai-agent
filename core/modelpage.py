"""Reads a model's own Hugging Face page (and the page of the model it was made from) and finds the run settings written there.

By code only: every value keeps the exact line it stands in, and settings of one command or one list stay together as one
config, because a page often gives several (thinking on / off, coding, long texts). Pages are untrusted text: flagcheck says what this
llama-server takes, configurator.check() what may be shown, and the user approves."""
from __future__ import annotations

import re
import shlex
from typing import Callable

from . import flagcheck, hf

SAMPLING = {"temperature": "--temp", "temp": "--temp", "top_p": "--top-p", "topp": "--top-p", "top_k": "--top-k", "topk": "--top-k", "min_p": "--min-p",
            "minp": "--min-p", "presence_penalty": "--presence-penalty", "presencepenalty": "--presence-penalty",
            "repetition_penalty": "--repeat-penalty", "repetitionpenalty": "--repeat-penalty", "repeat_penalty": "--repeat-penalty",
            "frequency_penalty": "--frequency-penalty"}
_VALUE = re.compile(r"(?<![\w-])(" + "|".join(sorted((k.replace("_", "[_ -]?") for k in SAMPLING), key=len, reverse=True)) + r")"
                    r"[`*\"'\s]*(?:=|:|\||\bof\b|\s)[`*\"'\s|=:]*(-?\d+(?:\.\d+)?)(?![\w.]*\d)", re.I)
_COMMAND = re.compile(r"(?:^|[\s/\\`$])(?:llama-server(?:\.exe)?|llama-cli(?:\.exe)?|llama (?:serve|server|cli))(?=\s)")
_OTHER = re.compile(r"\b(vllm|sglang|transformers|ollama|docker|lemonade|mlx|ktransformers)\b", re.I)
_BENCH = re.compile(r"bench|harness|\beval", re.I)
_INLINE = re.compile(r"`([^`\n]*(?<![\w-])--?[a-z][^`\n]*)`")
_CONTEXT = re.compile(r"context[^\n]{0,60}?(\d{1,3}(?:,\d{3})+|\d{4,7}|\d{2,4}\s?[KkMm])\b", re.I)
# the app sets these itself, or they name the author's own files and addresses
OWN = {"--model", "-m", "--hf-repo", "-hf", "-hfr", "--hf-file", "-hff", "--mmproj", "-mm", "--alias", "-a", "--host", "--port", "--api-key", "--prompt", "-p",
       "--conversation", "-cnv", "--n-predict", "--predict", "-n", "--color", "-co", "--file", "-f", "--seed", "-s", "--interactive", "-i", "--log-file"}
GROUPS = (("spec decoding", ("--spec-", "--draft", "-md")), ("experts and memory", ("--n-cpu-moe", "--cpu-moe", "--moe-cache", "--override-tensor", "--n-cpu-ffn",
          "--gpu-layers", "--fit", "--cache-type", "--load-mode", "--batch", "--ubatch", "--flash")), ("context", ("--ctx-size", "--rope", "--yarn")),
          ("template", ("--jinja", "--chat-template", "--reasoning")),
          ("sampling", ("--temp", "--top-", "--min-p", "--presence", "--repeat", "--frequency", "--samplers")))


def group(flag: str) -> str:
    return next((name for name, starts in GROUPS if flag.startswith(starts)), "other")


# --- which pages ---

def front(text: str) -> dict:
    """base_model and base_model_relation from the block at the top of the page."""
    m = re.match(r"\s*---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    head = m[1] if m else ""
    one = re.search(r"^base_model:[ \t]*(\S+)[ \t]*$", head, re.M)
    many = re.search(r"^base_model:[ \t]*\n((?:[ \t]*-[ \t]*\S+[ \t]*\n?)+)", head, re.M)
    inline = re.search(r"^base_model:[ \t]*\[([^\]]*)\]", head, re.M)
    names = re.split(r"[\s,]+", inline[1].strip()) if inline else [one[1]] if one else re.findall(r"-[ \t]*(\S+)", many[1]) if many else []
    relation = re.search(r"^base_model_relation:[ \t]*(\S+)", head, re.M)
    return {"base": [n.strip("\"'") for n in names if hf.REPO_RE.match(n.strip("\"'"))], "relation": relation[1] if relation else ""}


def pages(repo: str, readme: Callable = hf.readme) -> list[dict]:
    """[{repo, label, text}]: this page, then the page of the model it packs. "official" = written by the model's own makers."""
    out, seen = [], set()
    while repo and repo not in seen and len(out) < 3:
        seen.add(repo)
        try:
            text = readme(repo).replace("\r\n", "\n")
        except (ValueError, OSError):
            if not out:
                raise
            break
        top = front(text)
        packed = "gguf" in repo.lower() or top["relation"] == "quantized"     # someone else's file of an existing model
        out.append({"repo": repo, "label": "community" if packed else "official", "text": text})
        repo = top["base"][0] if packed and top["base"] else ""
    return out


# --- what stands on a page ---

def _blocks(lines: list[str]):
    """(line number, line, inside a code block?, heading above, sentence that leads in)"""
    fence, heading, lead = False, "", ""
    for i, line in enumerate(lines):
        bare = line.strip()
        if bare.startswith(("```", "~~~")):
            fence = not fence
            continue
        if not fence:
            if re.match(r"#{1,6}\s", bare):
                heading, lead = bare.lstrip("# ").strip("*: "), ""
            elif bare.endswith(":") and len(bare) < 160:
                lead = bare.strip("-*: ")
        yield i, line, fence, heading, lead


def _setting(specs: dict, flag: str, value, line: str, number: int) -> dict:
    said, new = {}, flagcheck.renamed(specs, flag)
    if new:                                          # another build's word for it: this build's word, and what the page really says is kept
        said = {"was": flag, "said": value if new[1] is None else flag.lstrip("-")}
        flag, value = new[0], value if new[1] is None else new[1]
    names = (specs.get(flagcheck._norm(flag)) or {}).get("names") or [flag]
    name = next((n for n in names if group(n) != "other"), max(names, key=len))
    return {"flag": name, "value": value, "line": line.strip(), "number": number + 1, "group": group(name), "problem": flagcheck.check(specs, flag, value), **said}


def _command(specs: dict, lines: list[str], i: int) -> tuple[list[dict], int]:
    """The settings of the command that starts on line i, and the line after it. Continued lines end with \\, ^ or a backtick."""
    parts: list[tuple[str, int]] = []
    while i < len(lines):
        raw = lines[i].rstrip()
        text = raw.split("#", 1)[0] if raw.lstrip().startswith("#") else raw
        more = bool(re.search(r"(?:^|\s)[\\^`]$", text))
        text = re.sub(r"[\\^`]$", "", text) if more else text
        try:
            tokens = shlex.split(text, posix=True)
        except ValueError:
            tokens = text.split()
        parts += [(t, i) for t in tokens]
        i += 1
        if not more:
            break
    start = next((k for k, (t, _n) in enumerate(parts) if re.search(r"llama(-server|-cli)?(\.exe)?$", t.strip("`$"))), 0)
    parts = parts[start + 1:]
    if parts and parts[0][0] in ("serve", "server", "cli"):
        parts = parts[1:]
    out, k = [], 0
    while k < len(parts):
        flag, n = parts[k]
        k += 1
        if not re.match(r"-{1,2}[A-Za-z]", flag):
            continue
        spec = specs.get(flagcheck._norm(flag))
        new = flagcheck.renamed(specs, flag)
        takes = int(new[1] is None) if new else spec["takes"] if spec else int(k < len(parts) and not re.match(r"-{1,2}[A-Za-z]", parts[k][0]))
        value = " ".join(t for t, _n in parts[k:k + takes]).rstrip("`") if takes and k < len(parts) else None
        k += takes
        if flag not in OWN and not (spec and OWN & set(spec["names"])):
            out.append(_setting(specs, flag, value, lines[n], n))
    return out, i


def _title(heading: str, lead: str, line: str = "") -> str:
    before = re.split(r"[`|]|\b(?:temp|top)", line, maxsplit=1, flags=re.I)[0].strip(" -*:#•")
    parts = [p for p in (heading, before if 3 < len(before) < 90 else lead) if p]
    return ": ".join(dict.fromkeys(parts))[:160] or "settings on the page"


def find(text: str, specs: dict) -> list[dict]:
    """[{title, kind, settings: [{flag, value, line, number, group, problem}]}], several per page, never mixed.
    kind: command, list (sampling values), text (a flag named in a sentence), benchmark (how a score was made), info (what the model can)."""
    lines = text.split("\n")
    found: list[dict] = []
    skip, run = 0, None                              # run = the list that is being read: one value per line, lines close together
    other = False                                    # inside a code block of another program
    for i, line, fence, heading, lead in _blocks(lines):
        if i < skip:
            continue
        if not fence:
            other = False
        if _COMMAND.search(" " + line) and re.search(r"\s-{1,2}[A-Za-z]", line + (" " + lines[i + 1] if i + 1 < len(lines) else "")) and not line.lstrip().startswith("#"):
            got, skip = _command(specs, lines, i)
            if got:
                found.append({"title": _title(heading, lead), "kind": "command", "settings": got})
            run = None
            continue
        if fence and re.search(r"\b(vllm serve|sglang|transformers serve|ollama run|docker )", line):
            other = True
        if other:
            continue
        values = {}
        for m in _VALUE.finditer(line):
            name = SAMPLING[re.sub(r"[ -]", "_", m[1].lower())]
            if name != "--temp" or 0 <= float(m[2]) <= 2:      # "temperature": 22 is the weather in an example of a tool
                values.setdefault(name, m[2])
        if values:
            new = [_setting(specs, f, v, line, i) for f, v in values.items()]
            single = len(values) == 1
            if single and run and i - run["last"] <= 3 and run["heading"] == heading and not {s["flag"] for s in new} & {s["flag"] for s in run["config"]["settings"]}:
                run["config"]["settings"] += new
                run["last"] = i
                continue
            config = {"title": _title(heading, lead, "" if single or fence else line), "kind": "benchmark" if _BENCH.search(line + heading) else "list", "settings": new}
            found.append(config)
            run = {"last": i, "heading": heading, "config": config} if single else None
            continue
        if not fence:
            for m in _INLINE.finditer(line):
                if _OTHER.search(m[1]):
                    continue
                got, _ = _command(specs, ["llama-server " + m[1]], 0)
                got = [dict(s, line=line.strip(), number=i + 1) for s in got if not s["problem"].startswith("this llama-server does not have")]
                if got:
                    found.append({"title": _title(heading, lead), "kind": "text", "settings": got})
            m = _CONTEXT.search(line.replace("*", ""))
            if m and len(line) < 300:
                found.append({"title": "how much context the model can take", "kind": "info", "settings": [
                    {"flag": "--ctx-size", "value": m[1], "line": line.strip(), "number": i + 1, "group": "context", "problem": "only what the model can take, not a setting"}]})
    return _tidy(found)


def _tidy(found: list[dict]) -> list[dict]:
    """The same settings written twice are one config; a lone sampling value is no config, except the temperature (Mistral gives only that)."""
    out, seen = [], set()
    for c in found:
        if c["kind"] in ("list", "benchmark") and len(c["settings"]) < 2 and c["settings"][0]["flag"] != "--temp":
            continue
        key = (c["kind"] == "info", tuple(sorted((s["flag"], str(s["value"])) for s in c["settings"])))
        if c["kind"] == "info" and any(o["kind"] == "info" for o in out):
            continue
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def read(repo: str, specs: dict, readme: Callable = hf.readme) -> dict:
    """{pages: [{repo, label, url}], configs: [{id, page, label, title, kind, settings}]}"""
    got, configs = pages(repo, readme), []
    seen = set()
    for p in got:
        for c in find(p["text"], specs):
            same = tuple(sorted((s["flag"], str(s["value"])) for s in c["settings"]))
            if same in seen:
                continue
            seen.add(same)
            configs.append(dict(c, id=len(configs) + 1, page=p["repo"], label=p["label"]))
    return {"pages": [{"repo": p["repo"], "label": p["label"], "url": f"{hf.BASE}/{p['repo']}"} for p in got], "configs": configs}


def ideas(config: dict) -> list[dict]:
    """One config as ideas for configurator.check(): only settings this llama-server takes, each with its line."""
    return [{"flag": s["flag"], "value": "on" if s["value"] is None else s["value"], "source": config.get("source") or f"{config['page']} ({config['label']}), line {s['number']}",
             "why": f"\u201c{s['line'][:200]}\u201d" + (f" The page says {s['was']}; your llama-server calls it {s['flag']}." if s.get("was") else ""), "tick": False} for s in config["settings"] if not s["problem"]]
