"""STARTS WITH WINDOWS (his wish, 12-26): a small file in his own startup folder, no service and no change in the registry. It starts without a window; timed jobs go on after the PC was restarted."""
from __future__ import annotations

import os
from pathlib import Path

from . import which_copy


def _file(base) -> Path | None:
    top = os.environ.get("APPDATA")
    folder = Path(top) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" if top else None
    return folder / f"{which_copy.title(base)}.vbs" if folder and folder.is_dir() else None


def view(base) -> dict:
    file = _file(base)
    return {"can": bool(file), "on": bool(file and file.is_file())}


def put(base, on: bool) -> dict:
    file = _file(base)
    if not file:
        raise ValueError("There is no startup folder on this PC.")
    if on:
        exe = Path(base) / "python3152" / "pythonw.exe"
        run = f'"{exe if exe.is_file() else "pythonw"}" "{Path(base) / "start.py"}" --quiet'
        file.write_text(f"' {which_copy.title(base)}: starts with Windows. Switched off in the app: gear, General.\nSet sh = CreateObject(\"WScript.Shell\")\nsh.CurrentDirectory = \"{base}\"\nsh.Run \"" + run.replace('"', '""') + '", 0, False\n', encoding="utf-8")
    else:
        file.unlink(missing_ok=True)
    return view(base)


def _shortcut(base) -> Path | None:
    top = os.environ.get("APPDATA")
    folder = Path(top) / "Microsoft" / "Windows" / "Start Menu" / "Programs" if top else None
    return folder / f"{which_copy.title(base)}.lnk" if folder and folder.is_dir() else None


def menu(base, on: bool | None = None, run=None) -> dict:
    """An entry in the Start menu (12-27 08:59). Windows lets no program pin itself; from the entry he pins it with a right click. on: None = only look."""
    import subprocess
    file, base = _shortcut(base), Path(base)
    if on is False and file:
        file.unlink(missing_ok=True)
    elif on and file:
        q = lambda p: "'" + str(p).replace("'", "''") + "'"      # noqa: E731
        ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(file)}); $s.TargetPath=[Environment]::GetFolderPath('System')+'\\wscript.exe'; $s.Arguments='\"'+{q(base / 'Symphony.vbs')}+'\"'; "
              f"$s.WorkingDirectory={q(base)}; $s.IconLocation={q(base / 'static' / 'img' / ('workshop.ico' if which_copy.workshop(base) else 'yours.ico'))}; $s.Save()")
        (run or subprocess.run)(["powershell", "-NoProfile", "-Command", ps], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60, check=False)
        if not run and not file.is_file():
            raise ValueError("Windows did not make the entry.")
    return {"can": bool(file), "on": bool(file and file.is_file()), "name": which_copy.title(base)}


def icon(base) -> None:
    """Once: his shortcut on the desktop gets the picture of the app. Without the shortcut nothing happens."""
    import subprocess
    base = Path(base)
    done = base / "config" / "shortcut_icon"
    if os.name != "nt" or done.exists() or which_copy.workshop(base):
        return
    done.write_text("done", encoding="utf-8")
    ps = (f"$f=[Environment]::GetFolderPath('Desktop')+'\\Symphony.lnk'; if (Test-Path $f) {{ $s=(New-Object -ComObject WScript.Shell).CreateShortcut($f); $s.IconLocation='{base / 'static' / 'img' / 'yours.ico'}'; $s.Save() }}")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60, check=False)
