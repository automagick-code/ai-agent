"""One question to the loaded model beside a chat, with the answer held to a JSON shape by llama-server. Not for the work in a chat: that has the model for itself. Used by the project sheet (a button on the Tools page)."""
from __future__ import annotations

import json
import re
import urllib.request

from . import today
from .asker import headers

SECONDS = 120
_WIN_PATH = re.compile(r"\b[A-Za-z]:\\[^\s\"'<>|*?]+")


def slashes(text: str) -> str:
    """C:\\rec\\monday.m4a -> C:/rec/monday.m4a in a question whose answer must be JSON. 12-21: held to valid JSON, the model cannot write a lone
    backslash; "\\m" is no JSON escape, so it was forced to another letter ("C:\\rec\\monday" came back as "C:<return>ec<tab>hursday"). Windows takes both."""
    return _WIN_PATH.sub(lambda m: m[0].replace("\\", "/"), str(text or ""))


def asker(port: int, seconds: float = SECONDS):
    """A function (question, shape, system) -> answer, without thinking."""
    def ask(question: str, shape: dict, system: str = "") -> dict:
        body = {"messages": [{"role": "system", "content": f"{system or 'You fill in the form you are given. Use only what you are shown, never guess.'}\n{today.say()}"}, {"role": "user", "content": slashes(question)}],
                "max_tokens": 1500, "stream": False, "chat_template_kwargs": {"enable_thinking": False}, "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": shape}}}
        request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers=headers(), method="POST")
        with urllib.request.urlopen(request, timeout=seconds) as response:
            return json.loads(json.loads(response.read())["choices"][0]["message"]["content"])
    return ask
