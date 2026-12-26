"""The folder a chat has of its own (core/chat_folder.py): what goes when the chat is deleted, saving its project, cleaning up its helper files."""
from __future__ import annotations

import time

from core import appdb, chat_folder, permissions, projects, steer


def _open(app, chat: str):
    if not chat:
        raise ValueError("Open a chat first.")
    appdb.open_db(app.base)
    return permissions.Access(app, chat)


def get(app, req):
    """For the question before a chat is deleted."""
    chat = str(req["query"].get("chat", ""))[:40]
    return chat_folder.look(app.base, chat, _open(app, chat))


def post(app, req):
    """{chat, leave: {goes, files}, keep}: the chat is deleted. {chat, save: true or false}. {chat, clean: true}: the helper files of its project go."""
    b = req["body"]
    chat = str(b.get("chat", ""))[:40]
    access = _open(app, chat)
    if isinstance(b.get("leave"), dict):
        end = time.monotonic() + 15                   # the page has just stopped the reply
        while steer.busy(chat) and time.monotonic() < end:
            time.sleep(.2)
    if steer.busy(chat) or b.get("clean") and steer.any_busy():
        raise ValueError("The model is still working. Stop it first, then try again.")
    if isinstance(b.get("leave"), dict):
        return {"said": chat_folder.leave(app.base, chat, access, b.get("keep") is True, b["leave"])}
    if "save" in b:
        chat_folder.save(app.base, chat, b["save"] is True)
        return {"said": "Saved: it stays when the chat is deleted." if b["save"] is True else "Not saved: it goes with the chat."}
    if b.get("clean") is True:
        chat_folder.helpers(app.base, projects._chats(app.base).get(chat), access, clean=True)
        return {"said": "The helper files are in the app's trash."}
    raise ValueError("Nothing to do.")


ROUTES = {("GET", "/api/chat-folder"): get, ("POST", "/api/chat-folder"): post}
