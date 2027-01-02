"""PICTURES HE PUTS INTO THE CHAT (his word 12-30: pasted from the Snipping Tool, they stay as long as the chat and go with it).
A picture is a file, pictures/<chat>/<number>-<letters>.png, beside his chats (core/home.py). It lies there and not in the folder of the chat: the model's files are asked about when a chat is deleted, a pasted picture is not.
Everywhere else a message stays plain text with one line for each picture: [picture 1: 1-ab12cd34.png 1200x800]. So nothing that reads, cuts, saves or compares messages has to know about pictures. Only core/picture_send.py puts the real ones in, right before a request goes out.
No comma stands in that line: the planner counts commas to see whether a wish has many parts."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
from pathlib import Path

from . import home

FOLDER, MOST, BIG, SIDE = "pictures", 500, 12_000_000, 20_000      # pictures of one chat; bytes; the longest side in pixels
AREA = 50_000_000                                     # a small file can unfold into a giant picture
SEEN = 8                                              # so many are sent to the model at most, the newest ones
KINDS = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
_NAME = re.compile(r"(\d{1,4})-[0-9a-f]{8}\.(png|jpg|webp|gif)")
MARK = re.compile(r"\[picture (\d{1,4}): (\d{1,4}-[0-9a-f]{8}\.(?:png|jpg|webp|gif)) (\d{1,5})x(\d{1,5})\]")
PAGE, PAGES, PAGES_KEPT = "Picture of the page: ", "pages", 12      # pictures of websites the model looked at (page_sight.py): a folder of their own, only the newest stay, his own are never counted with them
ON_PAGE = re.compile("^" + PAGE + MARK.pattern, re.M)
_lock = threading.Lock()


# ---------- is it one? ----------
def _jpeg(data: bytes) -> tuple[int, int]:
    at = 2
    while at + 9 < len(data) and data[at] == 0xFF:
        kind, long = data[at + 1], int.from_bytes(data[at + 2:at + 4], "big")
        if kind == 0xFF:                              # a filler
            at += 1
            continue
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[at + 7:at + 9], "big"), int.from_bytes(data[at + 5:at + 7], "big")
        at += 2 + long
    return 0, 0


def _webp(data: bytes) -> tuple[int, int]:
    kind = data[12:16]
    if kind == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    if kind == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
    return (int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF) if kind == b"VP8 " else (0, 0)


def look(data: bytes) -> tuple[str, int, int]:
    """(ending, width, height), by its bytes, never by its name. A cut off file counts as none: the model server refuses a chat with one in it."""
    kind, size = "", (0, 0)
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and b"IEND" in data[-64:]:
        kind, size = "png", (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
    elif data[:3] == b"\xff\xd8\xff" and b"\xff\xd9" in data[-64:]:
        kind, size = "jpg", _jpeg(data)
    elif data[:6] in (b"GIF87a", b"GIF89a") and len(data) > 13 and b";" in data[-64:]:
        kind, size = "gif", (int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little"))
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP" and int.from_bytes(data[4:8], "little") + 8 <= len(data):
        kind, size = "webp", _webp(data)
    if not kind or min(size) < 1:
        raise ValueError("That is no picture the app can use. It takes PNG, JPEG, WebP and GIF.")
    if len(data) > BIG or max(size) > SIDE or size[0] * size[1] > AREA:
        raise ValueError("That picture is too big.")
    return kind, *size


# ---------- the files ----------
def folder(base, chat: str) -> Path:
    name = re.sub(r"[^\w\-]", "", str(chat))[:60]
    if not name or name != str(chat):
        raise ValueError("There is no such chat.")
    return home.kept(base) / FOLDER / name


def _there(place: Path) -> list[tuple[int, str]]:
    return sorted((int(m[1]), p.name) for p in (place.iterdir() if place.is_dir() else ()) if (m := _NAME.fullmatch(p.name)))


def keep(base, chat: str, data: bytes) -> dict:
    """{n, name, w, h}. The app makes the name; what the file was called does not matter."""
    kind, w, h = look(data)
    place = folder(base, chat)
    with _lock:
        rows = _there(place)
        if len(rows) >= MOST:
            raise ValueError(f"This chat has {MOST} pictures already. Start a new chat for more.")
        n = rows[-1][0] + 1 if rows else 1
        name = f"{n}-{secrets.token_hex(4)}.{kind}"
        place.mkdir(parents=True, exist_ok=True)
        temp = place / f"{name}.tmp"
        temp.write_bytes(data)
        temp.replace(place / name)
    return {"n": n, "name": name, "w": w, "h": h}


def keep_page(base, chat: str, data: bytes) -> str:
    """One the model took of a website. Gives its line."""
    kind, w, h = look(data)
    place = folder(base, chat) / PAGES
    with _lock:
        had = _there(place)
        n = had[-1][0] % 9999 + 1 if had else 1
        name = f"{n}-{secrets.token_hex(4)}.{kind}"
        place.mkdir(parents=True, exist_ok=True)
        (place / name).write_bytes(data)
        for _n, old in had[:max(0, len(had) + 1 - PAGES_KEPT)]:
            (place / old).unlink(missing_ok=True)
    return f"[picture {n}: {name} {w}x{h}]"


def path(base, chat: str, name: str, page: bool = False) -> Path:
    file = folder(base, chat) / (PAGES if page else "") / str(name)
    if not _NAME.fullmatch(str(name)) or file.is_symlink() or not file.is_file():
        raise ValueError("This picture is not there any more.")
    return file


def by_number(base, chat: str, number: int) -> Path:
    name = next((name for n, name in _there(folder(base, chat)) if n == number), None)
    if not name:
        raise ValueError(f"There is no picture {number} in this chat.")
    return path(base, chat, name)


def drop(base, chat: str, name: str = "") -> None:
    """One he took out again before sending. Without a name: all of them, the chat is deleted."""
    if name:
        from . import picture_whole
        picture_whole.drop(base, chat, name)
        path(base, chat, name).unlink()
    else:
        shutil.rmtree(folder(base, chat), ignore_errors=True)


# ---------- the line in the message ----------
def words(text: str) -> str:
    """The message without the lines of its pictures: only this is what HE said (core/guard.py, core/asked.py, core/once.py)."""
    text = str(text)
    return re.sub(rf"\s*{MARK.pattern}", "", text) if "[picture " in text else text


def named(text: str) -> str:
    """For reading: "(picture 1)" in place of the whole line."""
    return MARK.sub(lambda m: f"(picture {m[1]})", str(text))


def for_planner(text: str) -> str:
    """The planner gets no picture. It has to know that there is one, else it plans a step that opens a file of this name."""
    return MARK.sub(lambda m: f"(Picture {m[1]} stands here in the chat. The worker sees it already, you do not. It is no file: no step to open it.)", str(text))


def tokens(w: int, h: int) -> int:
    """About what a model takes for a picture: one token for 32 x 32 pixels."""
    return min(max((w + 31) // 32 * ((h + 31) // 32), 64), 4096)


def tokens_in(text: str) -> int:
    """What the pictures of this text add. Each counts once, as it is sent once (core/picture_send.py)."""
    if "[picture " not in text:
        return 0
    return sum(list({m[2]: tokens(int(m[3]), int(m[4])) for m in MARK.finditer(text)}.values())[-SEEN:])


def estimate(messages: list, ascii_: bool = False) -> int:
    """Tokens of a chat, roughly: three characters for one, and its pictures."""
    text = json.dumps(messages, ensure_ascii=ascii_)
    return len(text) // 3 + tokens_in(text)
