"""ONE question to ONE outside service, as each of them wants it (their documentation, looked up 12-26). Text goes out, text comes back; no tools, no files.
Every way to fail becomes Refused with a plain reason; the key is never in it."""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

MOST_WORDS, MOST_BYTES = 8000, 4_000_000             # tokens of an answer, its thinking included; bytes of a reply
ANTHROPIC = "2023-06-01"
BUSY = (408, 429, 500, 502, 503, 504, 529)
SAID = {400: "it did not accept the request", 401: "the key is wrong or no longer valid", 402: "no money left on the account", 403: "it does not allow this", 404: "it does not know this model", 408: "it took too long", 413: "the text is too long for it", 429: "its limit is reached",
        500: "it has a fault", 502: "the model is down", 503: "no one there runs the model right now", 504: "it took too long", 529: "it is overloaded"}


class Refused(Exception):
    """rest: so many seconds this service is left alone."""

    def __init__(self, why: str, rest: float = 0) -> None:
        super().__init__(why)
        self.rest = rest


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):               # the key would go along to the new address
        return None


_opener = urllib.request.build_opener(_Stay)


def _request(service: dict, key: str, model: str, text: str) -> tuple[str, dict, dict]:
    kind, url = service["kind"], service["url"]
    if kind == "anthropic":
        return f"{url}/messages", {"x-api-key": key, "anthropic-version": ANTHROPIC}, {"model": model, "max_tokens": MOST_WORDS, "messages": [{"role": "user", "content": text}]}
    if kind == "gemini":
        name = urllib.parse.quote(model.removeprefix("models/"), safe="")
        return f"{url}/models/{name}:generateContent", {"x-goog-api-key": key}, {"contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": {"maxOutputTokens": MOST_WORDS}}
    body = {"model": model, "messages": [{"role": "user", "content": text}]}
    if kind == "openrouter":
        body["max_tokens"] = MOST_WORDS              # other addresses: some want another name for it, so it is left out
    return f"{url}/chat/completions", {"Authorization": f"Bearer {key}"} if key else {}, body


def _read(kind: str, d: dict) -> dict:
    """{"text", "model", "cost" (dollars or None), "tokens" [in, out], "cut"}. Refused when it answered that it will not."""
    if d.get("error"):                               # OpenRouter: also with status 200
        e = d["error"] if isinstance(d["error"], dict) else {"message": d["error"]}
        raise Refused(f"{SAID.get(e.get('code'), 'it answered with an error')} ({e.get('message')})", 300 if e.get("code") in BUSY else 0)
    if kind == "anthropic":
        text, end, use = "".join(b.get("text") or "" for b in d["content"] if b.get("type") == "text"), d.get("stop_reason"), d.get("usage") or {}
        tokens, model = [use.get("input_tokens"), use.get("output_tokens")], d.get("model")
    elif kind == "gemini":
        blocked = (d.get("promptFeedback") or {}).get("blockReason")
        if blocked:
            raise Refused(f"it does not want to answer this ({blocked})")
        one, use = d["candidates"][0], d.get("usageMetadata") or {}
        text, end = "".join(p.get("text") or "" for p in (one.get("content") or {}).get("parts") or [] if not p.get("thought")), one.get("finishReason")
        tokens, model = [use.get("promptTokenCount"), (use.get("candidatesTokenCount") or 0) + (use.get("thoughtsTokenCount") or 0)], d.get("modelVersion")
    else:
        one, use = d["choices"][0], d.get("usage") or {}
        if one.get("error"):
            raise Refused(f"it broke off ({(one['error'] or {}).get('message') if isinstance(one['error'], dict) else one['error']})", 120)
        text, end = (one.get("message") or {}).get("content"), one.get("finish_reason")
        text = "".join(p.get("text") or "" for p in text if isinstance(p, dict)) if isinstance(text, list) else text
        tokens, model = [use.get("prompt_tokens"), use.get("completion_tokens")], d.get("model")
    if not isinstance(text, str) or not text.strip():
        raise Refused("it does not want to answer this" if str(end).lower() in ("refusal", "content_filter", "safety", "prohibited_content", "blocklist") else "its answer was empty")
    cost = use.get("cost")
    return {"text": text.strip(), "model": str(model or ""), "cost": float(cost) if type(cost) in (int, float) else None, "tokens": [t if type(t) is int else None for t in tokens], "cut": str(end).lower() in ("length", "max_tokens")}


def _message(raw: bytes) -> str:
    try:
        e = json.loads(raw)
        e = e[0] if isinstance(e, list) else e
        e = e.get("error") if isinstance(e, dict) else ""
        return str(e.get("message") if isinstance(e, dict) else e or "")
    except (ValueError, IndexError, AttributeError):
        return ""


def ask(service: dict, key: str, model: str, text: str, seconds: float = 180) -> dict:
    """See _read. Refused: this service gives no answer now."""
    url, head, body = _request(service, key, model, text)
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8", "replace"), headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "LocalAgent/1", **head}, method="POST")
    end = time.monotonic() + seconds
    plain = lambda t: " ".join((str(t).replace(key, "[key]") if key else str(t)).split())[:200]
    try:
        with _opener.open(request, timeout=seconds) as response:
            raw = b""
            while more := response.read1(65536):     # some send blanks while they think: the clock counts all of it
                raw += more
                if time.monotonic() > end:
                    raise TimeoutError
                if len(raw) > MOST_BYTES:
                    raise Refused("its answer was far too long")
        return _read(service["kind"], json.loads(raw))
    except Refused as exc:
        raise Refused(plain(exc), exc.rest) from None
    except urllib.error.HTTPError as exc:
        wait, said = exc.headers.get("Retry-After") or "", plain(_message(exc.read(100_000)))
        rest = min(float(wait), 6 * 3600) if wait.isdigit() else 300
        why = "it sent us to another address, and the key does not go there" if 300 <= exc.code < 400 else SAID.get(exc.code, f"it answered with error {exc.code}")
        raise Refused(why + (f" ({said})" if said else ""), rest if exc.code in BUSY else 0) from None
    except (TimeoutError, urllib.error.URLError) as exc:
        late = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
        raise Refused(f"no answer in {seconds:g} seconds" if late else "it could not be reached", 120) from None
    except (OSError, http.client.HTTPException):
        raise Refused("the connection broke", 120) from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise Refused("its answer could not be read", 120) from None
