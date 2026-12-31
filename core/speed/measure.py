"""The measuring prompts and what a running llama-server says about its own speed.

Speeds come from the server's own "timings" (llama.cpp b12774, server_slot_stats::to_json): prompt_n, prompt_per_second,
predicted_n, predicted_ms, predicted_per_second, cache_n, and with speculative decoding draft_n and draft_n_accepted.
Every prompt is fixed, temperature is 0 and the server's prompt cache is off, so two runs measure the same work."""
from __future__ import annotations

import ast
import json
import statistics
import urllib.error
import urllib.request

from .. import asker

TOLERANCE = 0.05            # two runs further apart than this get a third
TURN_PROMPT, TURN_REPLY = 3000, 500      # a typical step of this app: tokens newly read, tokens written
# what the model writes in this app, counted over 1157 real replies (12-21): 74% thinking, 10% words to the user, 16% tool calls (code is in those)
MIX = {"think": 0.74, "chat": 0.10, "code": 0.08, "tool": 0.08}

_FILE = '''import json
from pathlib import Path


class Shelf:
    """Books on one shelf, saved as JSON."""

    def __init__(self, path):
        self.path = Path(path)
        self.books = []
        if self.path.is_file():
            self.books = json.loads(self.path.read_text(encoding="utf-8"))

    def add(self, title, author, pages):
        self.books.append({"title": title, "author": author, "pages": pages})
        self.save()

    def remove(self, title):
        self.books = [b for b in self.books if b["title"] != title]
        self.save()

    def longest(self):
        return max(self.books, key=lambda b: b["pages"])

    def save(self):
        self.path.write_text(json.dumps(self.books, indent=2), encoding="utf-8")
'''
# Three versions of each writing prompt, one per run: ngram guessing remembers what it wrote before, so asking the same thing twice
# would show it far faster than it is in real work.
_WORDS = ({}, {"Shelf": "Rack", "shelf": "rack", "Books": "Bottles", "books": "bottles", "title": "label", "author": "maker", "pages": "volume"},
          {"Shelf": "Garage", "shelf": "garage", "Books": "Bikes", "books": "bikes", "title": "name", "author": "brand", "pages": "gears"})
_TOPICS = (("how a refrigerator keeps food cold", "why the back of the fridge feels warm", ("heat", "warm", "cold")),
           ("how yeast makes bread rise", "why the baked bread is full of holes", ("gas", "bubble", "yeast")),
           ("how a rainbow appears in the sky", "why you never see one with the sun in front of you", ("light", "color", "colour")))
_LISTS = (("packing", "a packing list for a three-day hiking trip"), ("shopping", "a shopping list for a birthday party"),
          ("cleaning", "a cleaning plan for a small kitchen"))


def code_prompt(run: int) -> str:
    text = _FILE
    for old, new in _WORDS[run - 1].items():
        text = text.replace(old, new)
    return (f"Here is the file:\n\n```python\n{text}```\n\nAdd a method count(self) that returns how many there are, right after longest. "
            "Reply with the whole file in one code block and nothing else.")


def chat_prompt(run: int) -> str:
    what, end, _ = _TOPICS[run - 1]
    return f"Explain to a curious twelve-year-old {what}. Use four short paragraphs and plain words, and end with one sentence that says {end}."


def think_prompt(run: int) -> str:
    return ("A test fails: total([]) should be 0 but raises an error, and total([2, 3]) gives 6. Here is the code:\n```python\n"
            f"def total(items{run}):\n    result = items{run}[0] + 1\n    for x in items{run}[1:]:\n        result += x\n    return result\n```\n"
            "Find the cause of both and say how to repair it.")


def tool_prompt(run: int) -> str:
    name, what = _LISTS[run - 1]
    return (f"Use the write_file tool to create the file notes/{name}.txt. Its content is {what}: a title line, then ten lines that each "
            "start with a dash.")


TOOLS = [{"type": "function", "function": {"name": "write_file", "description": "Creates a text file.", "parameters": {
    "type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}}]


def filler(chunks: int) -> str:
    """Reading material like the app's own: code, a log, prose. Numbered, so no part repeats another exactly."""
    out = []
    for i in range(chunks):
        out.append(f"## Part {i}\nThe job named task-{i * 7 % 101} started at {i % 24:02d}:{i * 13 % 60:02d} and read {i * 37 + 5} rows from table_{i % 9}. "
                   f"Step {i} was finished by worker {i * 5 % 17}, which then waited for the next order.\n"
                   f"```python\ndef total_{i}(rows, limit={i * 3 + 2}):\n    found = [r for r in rows if r.size > {i * 11 % 97}]\n"
                   f"    return sum(r.price for r in found[:limit]) + {i}\n```\n"
                   f"[{i * 17 % 60:02d}.{i * 7 % 1000:03d}] INFO loader: file_{i}.csv read in {i * 3 % 50 + 1} ms, {i % 4} warnings\n")
    return "\n".join(out)


class ServerGone(Exception):
    """The server did not answer: it crashed, was stopped, or took far too long. str() = what the connection said."""


class Client:
    def __init__(self, port: int) -> None:
        self.base = f"http://127.0.0.1:{port}"

    def post(self, path: str, body: dict, timeout: float) -> dict:
        request = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers=asker.headers())
        try:
            with urllib.request.urlopen(request, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            raise ServerGone(f"the server answered with an error: {exc.read(400).decode('utf-8', 'replace')}") from exc
        except TimeoutError as exc:
            raise ServerGone("too slow") from exc
        except (OSError, ValueError) as exc:
            raise ServerGone("too slow" if "timed out" in str(exc) else f"connection lost: {exc}") from exc

    def tokens(self, text: str) -> int:
        return len(self.post("/tokenize", {"content": text}, 60).get("tokens") or [])

    def read_speed(self, prompt: str, timeout: float) -> dict:
        got = self.post("/completion", {"prompt": prompt, "n_predict": 1, "temperature": 0, "seed": 1, "cache_prompt": False}, timeout)
        return got.get("timings") or {}

    def reply(self, text: str, limit: int, timeout: float, tools=None, think: bool = False) -> tuple[dict, dict]:
        body = {"messages": [{"role": "user", "content": text}], "max_tokens": limit, "temperature": 0, "seed": 1, "stream": False,
                "cache_prompt": False, "chat_template_kwargs": {"enable_thinking": think}}
        if tools:
            body["tools"] = tools
        got = self.post("/v1/chat/completions", body, timeout)
        return (got.get("choices") or [{}])[0].get("message") or {}, got.get("timings") or {}


def twice(once) -> dict:
    """once(run number) -> speed. Two runs; a third when they differ by more than 5%, then the middle one counts.
    {"speed", "noise", "runs"}; noise = half the distance between the two runs that agree best, as a share of the speed."""
    runs = [once(1), once(2)]
    if min(runs) <= 0:
        raise ServerGone("the server reported no speed")
    if abs(runs[0] - runs[1]) / max(runs) > TOLERANCE:
        runs.append(once(3))
    speed = statistics.median(runs)
    s = sorted(runs)
    near = min(b - a for a, b in zip(s, s[1:]))
    return {"speed": round(speed, 2), "noise": round(near / 2 / speed, 4), "runs": [round(r, 2) for r in runs]}


# --- quality: a setting that makes the model talk nonsense is not a gain ---

def _babble(text: str) -> bool:
    words = text.split()
    return len(words) >= 40 and len(set(words)) < len(words) * 0.12


def looks_right(name: str, message: dict, cut: bool, run: int = 1) -> str:
    """'' or what is wrong. cut = the reply reached the length limit, so its end is missing."""
    text = message.get("content") or ""
    if name == "think":
        text = (message.get("reasoning_content") or "") + text
        return "the reply is empty" if not text.strip() else "the reply repeats itself" if _babble(text) else ""
    if name == "tool":
        try:
            call = message["tool_calls"][0]["function"]
            args = json.loads(call["arguments"]) if isinstance(call["arguments"], str) else call["arguments"]
            return "" if call["name"] == "write_file" and _LISTS[run - 1][0] in args["path"] and args["content"].strip() else "the tool call is wrong"
        except (KeyError, IndexError, TypeError, ValueError):
            return "" if cut else "no valid tool call came"
    if not text.strip():
        return "the reply is empty"
    if _babble(text):
        return "the reply repeats itself"
    if name == "code":
        body = text.split("```", 2)[1].partition("\n")[2] if "```" in text else text
        if "class " + _WORDS[run - 1].get("Shelf", "Shelf") not in body:
            return "the code is not the file that was asked for"
        if not cut:
            try:
                ast.parse(body)
            except SyntaxError:
                return "the code does not parse"
            return "" if "def count" in body else "the asked change is missing"
        return ""
    return "" if any(w in text.lower() for w in _TOPICS[run - 1][2]) else "the reply is not about the question"


# --- one full measurement ---

def sizes(client: Client, ctx: int, quick: bool) -> dict:
    """How many chunks make the ~2k and ~16k prompt with this model's own tokenizer (smaller when the context is smaller)."""
    per = max(1, client.tokens(filler(20)) / 20)
    room = max(400, ctx - 700)
    return {name: max(2, int(min(want, room) / per)) for name, want in (("short", 2000), ("long", 6000 if quick else 16000))}


def everything(client: Client, ctx: int, quick: bool, patience: dict | None = None, sizes_=None) -> dict:
    """patience = seconds each part took with plain auto: a trial that needs 3 times as long is stopped as too slow."""
    how = sizes_ or sizes(client, ctx, quick)
    out: dict = {"ctx": ctx, "parts": {}, "wrong": {}, "seconds": {}, "sizes": how}
    writing = out["writing"] = {}                              # per kind of text: tokens, time, guesses made and passed

    def wait(part: str) -> float:
        return max(45.0, 3 * patience[part]) if patience and patience.get(part) else 1800.0

    client.reply("Say hello.", 24, 1800)                       # the first answer pays for warming up; it does not count
    for part, chunks in how.items():
        def once(run: int, part=part, chunks=chunks) -> float:
            t = client.read_speed(f"Run {run}.\n" + filler(chunks), wait(part))
            out["seconds"][part] = max(out["seconds"].get(part, 0), (t.get("prompt_ms") or 0) / 1000)
            out.setdefault("tokens", {})[part] = t.get("prompt_n")
            return float(t.get("prompt_per_second") or 0)
        out["parts"]["read_" + part] = twice(once)
    limit = min(160 if quick else 384, max(64, ctx // 4))
    for part, ask, tools in (("think", think_prompt, None), ("code", code_prompt, None), ("chat", chat_prompt, None), ("tool", tool_prompt, TOOLS)):
        def once(run: int, part=part, ask=ask, tools=tools) -> float:
            message, t = client.reply(ask(run), limit, wait(part), tools, part == "think")
            out["seconds"][part] = max(out["seconds"].get(part, 0), ((t.get("prompt_ms") or 0) + (t.get("predicted_ms") or 0)) / 1000)
            sums = writing.setdefault(part, {"n": 0, "ms": 0.0, "drafted": 0, "accepted": 0})
            for key, name in (("n", "predicted_n"), ("ms", "predicted_ms"), ("drafted", "draft_n"), ("accepted", "draft_n_accepted")):
                sums[key] += t.get(name) or 0
            wrong = looks_right(part, message, (t.get("predicted_n") or 0) >= limit, run)
            if wrong:
                out["wrong"][part] = wrong
            return float(t.get("predicted_per_second") or 0)
        out["parts"]["write_" + part] = twice(once)
    drafted, accepted = (sum(w[k] for w in writing.values()) for k in ("drafted", "accepted"))
    out["drafted"], out["accepted"] = drafted, accepted
    out["pass_rate"] = round(accepted / drafted, 3) if drafted else None
    p = {k: v["speed"] for k, v in out["parts"].items()}
    out["read"] = round(2 / (1 / p["read_short"] + 1 / p["read_long"]), 1)
    out["write"] = round(1 / sum(share / p["write_" + k] for k, share in MIX.items()), 2)       # weighted as the app really writes
    out["turn"] = round(TURN_PROMPT / out["read"] + TURN_REPLY / out["write"], 3)
    out["noise"] = round(statistics.mean(v["noise"] for v in out["parts"].values()), 4)
    return out
