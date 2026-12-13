"""Read and write the Windows clipboard through PowerShell (keeps non-English text intact)."""
from __future__ import annotations

import base64
import subprocess


def _ps(script: str, data: str = "") -> str:
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              input=data, capture_output=True, text=True, encoding="ascii", timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The clipboard did not answer in time.") from exc
    if done.returncode:
        raise ValueError("Clipboard failed: " + done.stderr.strip()[:300])
    return done.stdout.strip()


def copy(text: str) -> str:
    packed = base64.b64encode(text.encode("utf-8")).decode("ascii")   # plain letters survive the pipe
    _ps("Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString("
        "[Convert]::FromBase64String([Console]::In.ReadToEnd())))", packed)
    return f"Copied {len(text)} characters to the clipboard."


def paste() -> str:
    packed = _ps("$t = Get-Clipboard -Raw; if ($t) "
                 "{ [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($t)) }")
    return base64.b64decode(packed).decode("utf-8", "replace").replace("\r\n", "\n")
