"""TOOLS BY PROJECT (his word, 12-25 22:08): a tool can be on, ask or off only in one project, whatever stands on the Tools page. Off everywhere and on here = it exists only in this project, and takes no room in the other chats.
Kept in project_tools.json: project -> {tool: state}."""
from __future__ import annotations

from . import home, options, plan_view, projects


def _all(base) -> dict:
    return plan_view.load(home.kept(base) / "project_tools.json", {})


def of(base, project_id) -> dict:
    return {k: v for k, v in (_all(base).get(str(project_id)) or {}).items() if v in options.TOOL_STATES}


def put(base, project_id: int, name: str, state) -> None:
    """state None = as on the Tools page."""
    if state is not None and state not in options.TOOL_STATES:
        raise ValueError(f"Choose one of {', '.join(options.TOOL_STATES)}.")
    if not projects.get(project_id) or not options.known(f"tool.{name}"):
        raise ValueError("There is no such project or tool.")
    with projects._lock:
        rows = _all(base)
        mine = {k: v for k, v in {**(rows.get(str(project_id)) or {}), name: state}.items() if v}
        plan_view.save(home.kept(base) / "project_tools.json", {k: v for k, v in {**rows, str(project_id): mine}.items() if v})


def apply(base, project_id, access) -> None:
    """For this reply only."""
    mine = of(base, project_id)
    if mine:
        access.opt.saved = {**access.opt.saved, **{f"tool.{k}": v for k, v in mine.items()}}


def names(opt) -> list[dict]:
    """Every tool there is, with what stands on the Tools page."""
    from . import agent_tools, cards
    rows = [s["function"]["name"] for _a, s in agent_tools.SPECS] + sorted({r["name"] for r in cards.every() if r["kind"] in ("recipe", "script", "mcp")})
    return [{"name": n, "usual": opt(f"tool.{n}")} for n in dict.fromkeys(rows)]
