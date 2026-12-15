"""What the agent may do (allow / ask / off) and which folders its file tools may touch."""
from __future__ import annotations

from pathlib import Path

ACTIONS = ("read", "change", "delete", "run", "web")
MODES = ("allow", "ask", "off")
DEFAULTS = {"read": "allow", "change": "allow", "delete": "ask", "run": "allow", "web": "allow"}


def modes(settings: dict) -> dict:
    saved = settings.get("permissions") or {}
    return {a: saved.get(a) if saved.get(a) in MODES else DEFAULTS[a] for a in ACTIONS}


def check_edits(settings: dict) -> bool:
    """Run a project's tests after the model changed its code? On unless switched off."""
    return settings.get("check_edits") is not False


def default_folder(base: Path) -> Path:
    """The project that holds this app, so "ai agent" works without being told."""
    return base.parent if (base.parent / "AGENTS.md").is_file() else Path.home() / "AgentWork"


class Access:
    def __init__(self, app) -> None:
        settings = app.settings.load()
        self.modes = modes(settings)
        self.any = bool(settings.get("any_folder"))
        listed = [str(f) for f in settings.get("folders") or [] if str(f).strip()]
        self.roots = [Path(f).expanduser().resolve() for f in listed] or [default_folder(app.base).resolve()]
        self.project = default_folder(app.base).resolve()
        self.protected = (app.base / "config").resolve()   # holds these permissions

    def resolve(self, text: str) -> Path:
        """Relative paths start in the first folder. Raises ValueError outside the allowed folders."""
        path = Path(str(text or ".")).expanduser()
        path = (path if path.is_absolute() else self.roots[0] / path).resolve()
        if not self.any and not any(path == r or r in path.parents for r in self.roots):
            allowed = ", ".join(str(r) for r in self.roots)
            raise ValueError(f"{path} is outside the allowed folders ({allowed}). The user can add it on the Tools page.")
        return path

    def writable(self, text: str) -> Path:
        path = self.resolve(text)
        if path == self.protected or self.protected in path.parents:
            raise ValueError("The app's own settings cannot be changed by tools.")
        return path
