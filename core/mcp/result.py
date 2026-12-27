"""What a server sent back, as text for the model. Pictures, files and very long answers go to a file; the text says where."""
from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from .schema import HIDDEN

PLACE = Path(tempfile.gettempdir()) / "local-agent-mcp"
KEEP = 2 * 86400


def tidy() -> None:
    for folder in PLACE.glob("*"):
        try:
            if time.time() - folder.stat().st_mtime > KEEP:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            continue


def _put(raw: bytes, ending: str) -> Path:
    folder = PLACE / time.strftime("%Y%m%d")
    if not folder.is_dir():                       # once a day
        tidy()
        folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex[:10]}{ending}"
    path.write_bytes(raw)
    return path


def _file(data, kind: str, word: str) -> str:
    try:
        raw = base64.b64decode(str(data or ""), validate=False)
    except (binascii.Error, ValueError):
        return f"[{word}: could not be read]"
    ending = mimetypes.guess_extension(kind.split(";")[0].strip()) or ".bin"
    try:
        return f"[{word}, {kind or 'unknown type'}, {len(raw):,} bytes, saved as {_put(raw, ending)}]"
    except OSError as exc:
        return f"[{word}, {len(raw):,} bytes, could not be saved: {exc}]"


def _clean(text) -> str:
    """No hidden characters, and nothing that looks like the app's own notes."""
    text = HIDDEN.sub("", str(text or "").replace("\r\n", "\n"))
    return re.sub(r"\[(app note|check)\]", r"(\1)", text, flags=re.I)


def text_of(found: dict) -> str:
    parts, texts = [], []
    for one in found.get("content") if isinstance(found.get("content"), list) else []:
        if not isinstance(one, dict):
            continue
        kind = one.get("type")
        if kind == "text":
            texts.append(_clean(one.get("text")))
            parts.append(texts[-1])
        elif kind in ("image", "audio"):
            parts.append(_file(one.get("data"), str(one.get("mimeType") or ""), "picture" if kind == "image" else "sound"))
        elif kind == "resource_link":
            parts.append(f"[link: {_clean(one.get('title') or one.get('name'))} {_clean(one.get('uri'))}" + (f" - {_clean(one.get('description'))[:300]}" if one.get("description") else "") + "]")
        elif kind == "resource" and isinstance(one.get("resource"), dict):
            it = one["resource"]
            if it.get("blob") is not None:
                parts.append(f"{_clean(it.get('uri'))}: " + _file(it["blob"], str(it.get("mimeType") or ""), "file"))
            else:
                parts.append(f"[{_clean(it.get('uri'))}]\n{_clean(it.get('text'))}")
    if "structuredContent" in found and found["structuredContent"] is not None:
        data = found["structuredContent"]
        if not any(_same(t, data) for t in texts) and not (texts and _shown(data, texts)):
            parts.append(_clean(json.dumps(data, ensure_ascii=False, indent=1)))
    return "\n".join(p for p in parts if p.strip()).strip()


def _same(text: str, data) -> bool:
    try:
        return json.loads(text) == data
    except ValueError:
        return False


def _shown(data, texts: list) -> bool:
    """Many servers put the same answer in twice: as text, and as {"result": ...} or {"content": ...}."""
    if not (isinstance(data, dict) and len(data) == 1):
        return False
    inner = next(iter(data.values()))
    if isinstance(inner, list):
        return len(inner) == len(texts) and all(str(a) == b or _same(b, a) for a, b in zip(inner, texts))
    return str(inner) == "\n".join(texts) or _same("\n".join(texts), inner)


def short(text: str, limit: int) -> str:
    """Cut in the middle like a command's output; the whole text is in a file that read_file can open."""
    if len(text) <= limit:
        return text
    try:
        where = f"; the whole answer is in {_put(text.encode('utf-8', 'replace'), '.txt')} (read_file with start_line, or search_files)"
    except OSError:
        where = ""
    return f"{text[:limit * 3 // 4]}\n[... {len(text) - limit:,} of {len(text):,} characters cut{where} ...]\n{text[-limit // 4:]}"
