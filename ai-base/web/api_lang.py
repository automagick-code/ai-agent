"""The clock's side of the app: starts what is due as if the user had written it in that chat, and hands the page what it must show."""
from __future__ import annotations

import threading

from core import approvals
from core.lang import app as lang_app
from core.lang import clock
from core.lang.ask import B, T, o


def news(app, req):
    """What came from the clock and does not stand in the chat yet. had = what the page has put there."""
    had = req["body"].get("had")
    return {"news": clock.news(app.base, [n for n in had if isinstance(n, int)] if isinstance(had, list) else ())}


def _work(app):
    def work(chat: str, message: str) -> tuple[str, bool]:
        from . import api_agent
        port = app.server.status().get("port")
        if not port:
            raise ValueError("no model is loaded")
        text = ""
        for ev in api_agent.run(app, port, [{"role": "user", "content": message}], None, chat):
            if ev.get("type") == "approve":           # nobody is there: no yes, no deed
                approvals.answer(str(ev.get("id")), False)
            elif ev.get("type") == "tool":
                text = ""
            elif ev.get("type") == "content":
                text += ev.get("text", "")
            elif ev.get("type") == "error":
                raise ValueError(ev.get("message") or "the model stopped")
        return text.strip() or "It ended without a result.", False
    return work


def _is_so(app):
    def is_so(what: str, text: str) -> bool:
        ask = lang_app.asker(app.server.status()["port"], lambda: False)
        got = ask(f"The question was: is this so right now: {what}\nWhat was found:\n<<<\n{text[:5000]}\n>>>\n\n- so: true only when what was found clearly says that it is so; not known or not found = false. - why: in a few words.", o(why=T, so=B), "", False)
        return isinstance(got, dict) and got.get("so") is True
    return is_so


def start(app) -> None:
    from . import api_control
    threading.Thread(target=clock.loop, args=(app, _work(app), _is_so(app), api_control.wake), daemon=True).start()


ROUTES = {("POST", "/api/lang/news"): news}
