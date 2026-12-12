"""Reads Unsloth's run commands for a model straight from their guide. No model needed."""
from __future__ import annotations

import re
import shlex
from typing import Callable

from . import agent_web, hf

LINK = re.compile(r"https://(?:docs\.)?unsloth\.ai/[\w/.\-]*[\w/]")
# set by the app, by you, or by llama.cpp's own auto mode
SKIP = {"-m", "--model", "-hf", "--hf-repo", "--mmproj", "--alias", "--port", "--host", "--jinja", "-c", "--ctx-size",
        "-ngl", "--n-gpu-layers", "--gpu-layers", "--reasoning", "--chat-template-kwargs", "--ple", "-fa", "-n",
        "-p", "--prompt", "-cnv", "--seed", "--api-key"}
SAMPLING = {"--temp", "--top-k", "--top-p", "--min-p", "--presence-penalty"}
MENTION = re.compile(r"(?<![\w-])(--spec-type|--spec-draft-n-max|--load-mode|--lazy-mode|-ot)[ \t]+[\"']?([^\s\"'`,;()]+)")


def find(repo: str, readme: Callable = hf.readme, read: Callable = agent_web.fetch,
         search: Callable = agent_web.search) -> tuple[str, str]:
    """(url, page text) of the Unsloth guide for this model, or ('', '')."""
    name = re.sub(r"[-_]GGUF$", "", repo.split("/")[-1], flags=re.I)
    links: list[str] = []
    for get in (lambda: readme(repo), lambda: search(f"unsloth docs how to run {name} llama.cpp")):
        try:
            links = [u.rstrip("/") for u in LINK.findall(get()) if "/docs/" in u or "docs." in u]
        except (ValueError, OSError):
            continue
        family = re.split(r"[-_]", name.lower())[0]
        links.sort(key=lambda u: family not in u.lower())
        for url in dict.fromkeys(links[:4]):
            for page in (url + ".md", url):
                try:
                    text = read(page)
                except (ValueError, OSError):
                    continue
                if "llama" in text and "--" in text:
                    return url, text
    return "", ""


def _tokens(line: str) -> list[str]:
    try:
        return shlex.split(line.replace("\\", " "))
    except ValueError:
        return line.split()


def flags(text: str, repo: str) -> list[dict]:
    """[{flag, value}] from the guide's commands; commands for this exact model win."""
    name = re.sub(r"[-_]GGUF$", "", repo.split("/")[-1], flags=re.I).lower()
    lines = re.sub(r"\\[ \t]*\n", " ", text).splitlines()
    commands = [x for x in lines if re.search(r"llama-(server|cli)", x) and " -" in x]
    commands = [x for x in commands if name in x.lower()] or commands
    found: dict[str, str] = {}
    sampled = False
    for command in commands:
        parts, here = _tokens(command), {}
        for i, part in enumerate(parts):
            if part.startswith("-") and not part.lstrip("-")[:1].isdigit():
                value = parts[i + 1] if i + 1 < len(parts) and not parts[i + 1].startswith("--") else ""
                here[part] = value.rstrip("`.,")
        for flag, value in here.items():
            if flag not in SKIP and not (flag in SAMPLING and sampled):
                found.setdefault(flag, value)
        sampled = sampled or "--temp" in here
    for flag, value in MENTION.findall("\n".join(lines)):   # settings the guide only mentions in a sentence
        found.setdefault(flag, value.rstrip("."))
    return [{"flag": f, "value": v} for f, v in found.items()]


def ideas(repo: str, **how) -> tuple[list[dict], str]:
    url, text = find(repo, **how)
    out = [dict(i, source="Unsloth's guide", why="Unsloth's run command for this model." + (
        " Changes how replies are worded, so it is left unticked." if i["flag"] in SAMPLING else ""),
        tick=i["flag"] not in SAMPLING) for i in flags(text, repo)]
    return out, url
