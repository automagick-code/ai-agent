"""MESSAGES FROM OUTSIDE (his wish, 12-27; OFF as it comes): he talks to his agent from his phone, anywhere. Page Security, Trusted connections.
way.py      what every way can do: hear, say, send a file. A new way = one more file way_NAME.py with a class Way, nothing else has to be changed.
way_telegram.py (with telegram_api.py), way_mail.py (with mail_trust.py, mail_text.py), way_page.py (with page_*.py, qr.py and static/phone): the three there are.
line.py     one way at work: it listens; reply.py: what comes in goes into a chat of its own (talk.py), the answer goes back. orders.py: /stop, /status, /new, /jobs. arrived.py: files, voice, forwarded text.
may.py      what may be answered from outside, and what never. outbox.py: what the app sends by itself (timed jobs, tool.py, quiet time). desk.py: switches all of it on and off.
Nothing connects before he switches a way on, and the workshop copy never does."""
import time

MARK = "phone-"                                       # his chats from outside are called phone-WAY-NUMBER
live = {"on": False, "work": 0, "until": 0.0}         # on: a way is switched on (then the tool "phone" is in the prompt); work: messages in work; until: so long the model stays loaded


def on() -> bool:
    return live["on"]


def busy() -> bool:
    """For main.py: with the window closed the model is unloaded, but not in the middle of a talk from outside."""
    return live["work"] > 0 or time.monotonic() < live["until"]
