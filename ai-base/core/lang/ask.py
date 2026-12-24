"""ASK THE MODEL, the one way every piece does it. A question with a fixed form of answer; what can go wrong is handled here and nowhere else:
no answer or cut off -> shorter; wrong form -> says what was wrong; a refused answer that comes again -> no answer; too much text -> the lists get shorter;
the model is not there -> wait for it, then the user. No usable answer in the end is {}, and every table has a way for that."""
from __future__ import annotations

import json
import re
import time
import urllib.error

from ..loops.engine import Stopped

SYSTEM = "You help an app to do a job for a user. The app runs the process; you judge what is shown. Answer only in the asked form, short and exact, in the language of the user's own message, never in that of his files."
WAIT = 180                                            # seconds the app waits for a model that is not there
T, N, B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
RAW = {"type": "string", "raw": True}                 # a command, a file: every space and line break counts


def clean(shape):
    """The form as the model's server wants it, without our own marks."""
    if isinstance(shape, dict):
        if "anyOf" in shape:                          # one of several forms; the fields of all of them together are only for us (fit)
            return {"anyOf": clean(shape["anyOf"])}
        return {k: clean(v) for k, v in shape.items() if k != "raw"}
    return [clean(v) for v in shape] if isinstance(shape, list) else shape


def fit(answer, shape: dict):
    """The answer in exactly the asked form: wrong kinds go, too long lists are cut. None = nothing usable."""
    kind = shape.get("type")
    if "enum" in shape:                               # "Answer." or "SUM": it is clear what is meant
        plain = lambda x: str(x).strip(" .\"'`\n").lower()   # noqa: E731
        return answer if answer in shape["enum"] else next((x for x in shape["enum"] if plain(x) == plain(answer)), None) if isinstance(answer, str) else None
    if isinstance(answer, str) and (kind == "object" or kind == "array" and answer.lstrip()[:1] == "["):      # the form inside of a text
        try:
            answer = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", answer))
        except ValueError:
            return None
    if kind == "object" and isinstance(answer, list) and len(answer) == 1:
        answer = answer[0]
    if kind == "array" and not isinstance(answer, list) and answer not in (None, ""):
        answer = [answer]
    if kind == "object":
        if not isinstance(answer, dict):
            return None
        if "properties" not in shape:
            return answer
        return {k: v for k, spec in shape["properties"].items() if (v := fit(answer.get(k), spec)) is not None} or None
    if kind == "array":
        return [v for x in answer if (v := fit(x, shape["items"])) is not None][:shape.get("maxItems", 100)] if isinstance(answer, list) else None
    if kind == "integer":
        if isinstance(answer, float) and answer.is_integer() or isinstance(answer, str) and re.fullmatch(r"\s*-?\d{1,9}\s*", answer):
            answer = int(answer)
        return answer if isinstance(answer, int) and not isinstance(answer, bool) else None
    if kind == "boolean":
        return answer if isinstance(answer, bool) else {"true": True, "yes": True, "false": False, "no": False}.get(answer.strip().lower()) if isinstance(answer, str) else None
    if not isinstance(answer, str):
        return None
    return answer if shape.get("raw") else " ".join(answer.split())[:4000]


def o(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props)}


def either(*forms) -> dict:
    """One of these forms: each has only the fields that it needs."""
    fields: dict = {}
    for f in forms:
        for k, v in f["properties"].items():
            old = fields.get(k)
            fields[k] = {"type": "string", "enum": [*old["enum"], *(x for x in v["enum"] if x not in old["enum"])]} if old and "enum" in old and "enum" in v else old or v
    return {"type": "object", "anyOf": list(forms), "properties": fields}


def l(items: dict, most: int, least: int = 0) -> dict:
    return {"type": "array", "items": items, "maxItems": most, "minItems": least}


def one(*names) -> dict:
    return {"type": "string", "enum": list(names)}


class Many(list):
    """Lines of a question that may be cut when it gets too long; the first ones matter most."""


def words(question, share: float = 1.0) -> str:
    if isinstance(question, str):
        return question
    out = []
    for part in question:
        if isinstance(part, Many):
            keep = max(1, int(len(part) * share))
            out += [str(x) for x in part[:keep]] + ([f"[{len(part) - keep} more left out]"] if keep < len(part) else [])
        elif part is not None:
            out.append(str(part))
    return "\n".join(out)


def _why(exc: Exception) -> tuple[str, str]:
    """(gone | long | cut, text)."""
    text = str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        try:
            text += " " + exc.read().decode("utf-8", "replace")[:500]
        except Exception:
            pass
        if exc.code == 503:
            return "gone", text
    if "context" in text.lower() and any(w in text.lower() for w in ("exceed", "too long", "too large", "size")):
        return "long", text
    if isinstance(exc, (ConnectionError, urllib.error.URLError)) and not isinstance(exc, urllib.error.HTTPError) and not isinstance(getattr(exc, "reason", None), TimeoutError):
        return "gone", text
    return "cut", text


AGAIN = re.compile(r"tried already|looked for|looked enough|stands above|was changed since|passes now|shows nothing|do something else|that failed|could not be used|does not work")


def _same(a, b) -> bool:
    return json.dumps(a, sort_keys=True, ensure_ascii=False).lower() == json.dumps(b, sort_keys=True, ensure_ascii=False).lower()


GONE = "The model does not answer. Is it loaded (App page)? Say \"go on\" when it is."


def ask(s, question, shape: dict, system: str = "", think: bool = False, ok=None, tokens: int = 0) -> dict:
    """ok(answer) -> "" or what is wrong with it."""
    job, share, extra, refused, waited, tries, asked, guesses = s.job, 1.0, "", [], 0.0, 0, 0, 0
    thinks = think
    while tries < 3:
        if job.stopped():
            raise Stopped()
        text = words(question, share) + extra
        tries += 1
        t0 = time.monotonic()
        try:
            got = job.asker(text, clean(shape), system or SYSTEM, think, tokens) if tokens else job.asker(text, clean(shape), system or SYSTEM, think)
        except Stopped:
            raise
        except Exception as exc:
            kind, why = _why(exc)
            s.asked.append({"question": text, "answer": f"(no answer: {why[:300]})", "s": round(time.monotonic() - t0, 1)})
            if kind == "gone":
                if waited < WAIT:                     # it may be loading, or being started again
                    waited += 10
                    tries -= 1
                    job.say("Waiting for the model")
                    job.rest(10)
                    continue
                asked += 1
                if asked > 2:
                    break
                s.ask_user(GONE, ["go on"])
                waited = 0.0                          # his answer is used once; still nothing after that: this question stays without an answer
                continue
            share = share / 2 if kind == "long" else share
            extra = "" if kind == "long" else "\n- Keep it short: only the most important."
            think = False if kind == "cut" and tries == 2 else think
            continue
        s.forget(GONE)                                # it is there again: when it is gone another time, he is asked another time
        s.asked.append({"question": text, "answer": got, "s": round(time.monotonic() - t0, 1)})
        good = fit(got, shape)
        if not good or (set(shape.get("required") or ()) - set(good) and not any(good.values())):
            extra = "\n- Your last answer did not have the asked form."
            s.asked[-1]["refused"] = "not the asked form"
            continue
        wrong = ok(good) if ok else ""
        deep, wrong = wrong.startswith("^") or bool(AGAIN.search(wrong)), wrong.lstrip("^")      # another idea is needed, not only another form
        soft, wrong = wrong.startswith("~"), wrong.lstrip("~")     # ~ = a guess of the app, not a fact: said twice, and the model still means it, then the model may be right (12-23: "http://" read as drive p, six answers thrown away)
        guesses = guesses + 1 if soft else 0
        if not wrong or guesses >= 3:
            job.d["silent"] = 0
            return good
        if soft and any(_same(good, r) for r in refused):
            job.d["silent"] = 0
            return good
        if any(_same(good, r) for r in refused):      # it says the same again: more asking brings nothing
            break
        refused.append(good)
        s.asked[-1]["refused"] = wrong[:300]
        extra = f"\n- Your last answer can not be used: {wrong}"
        if thinks and not deep and len(refused) == 1:                 # it has thought about it: only that one thing must be put right (12-23: 20 to 30 s of new thinking for a quote or a bracket)
            think, extra = False, f"\n\nYour last answer was:\n{json.dumps(good, ensure_ascii=False)[:9000]}\nIt can not be used: {wrong}\nGive the whole answer again with just that put right, all the rest as it was."
        else:
            think = thinks
    job.d["silent"] += 0 if refused else 1            # an answer that was refused is still a model that answers
    return {}
