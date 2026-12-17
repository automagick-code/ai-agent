"""The "tool" tool: find, look at, use, make, change and undo tools. One tool instead of nine, to keep the list short."""
from __future__ import annotations

import json
from pathlib import Path

from . import alike, cards, memo, recipes


def builtin() -> dict[str, str]:
    from .agent_tools import SPECS
    return {s["function"]["name"]: s["function"]["description"] for _a, s in SPECS}


def find(opt, project_id, text: str) -> str:
    words, out = memo.words(text), []
    rows = recipes.listing(project_id, opt)
    for row in rows:
        line = recipes.line(row)
        if not words or words & memo.words(line.replace("_", " ")):
            out.append("- " + line)
    for name, about in builtin().items():
        if words and words & memo.words(f"{name.replace('_', ' ')} {about}"):
            out.append(f"- {name} [built in]: {about[:160]}" + (" (switched off by the user)" if opt(f"tool.{name}") == "off" else ""))
    if not out:
        return ("Nothing fits. " if words else "No recipes or scripts yet. ") + ("All of your own: " + ", ".join(r["name"] for r in rows) if rows else "You can make one with op make.")
    return "\n".join(out[:40]) + "\nRun your own tools with op use, name and inputs."


def look(opt, project_id, name: str) -> str:
    rows, about = cards.find(name, project_id), builtin().get(name)
    if not rows and not about:
        raise ValueError(f"There is no tool called {name}. op find lists them.")
    count, share = cards.rate(name)
    out = [f"{name}" + (f": {about}" if about else "")]
    out.append(f"Worked {round(100 * (1 - share))}% of the last {count} calls." if count else "Not used yet.")
    for row in rows:
        out.append(f"Card for {'this project' if row['project_id'] else 'everywhere'}, version {row['version']} ({row['status']}):\n{recipes.as_text(row)}")
        out += [f"  v{v['version']} {v['status']}: {v['what']}" + (f" (why: {v['why']})" if v["why"] else "") for v in cards.versions(row["id"])[:8]]
    return "\n".join(out)


def mine(name: str, project_id) -> dict:
    """One of the agent's own tools, this project's first."""
    rows = [r for r in cards.find(name, project_id) if r["kind"] in ("recipe", "script")]
    if not rows:
        raise ValueError(f"You have no recipe or script called {name}. op find lists them.")
    return rows[-1]


def change(base: Path, opt, args: dict, project_id, folder: str = "", worked: dict | None = None, failed=(), allowed: bool = False, who: str = "agent") -> str:
    """op make and op change. worked: the call that just worked (then a recipe needs no test). allowed: the user said yes."""
    op, where, why = args.get("op"), str(args.get("where") or "project"), str(args.get("why") or "")
    project = None if where == "always" or not project_id else project_id
    if op == "change":
        what, name = str(args.get("what") or "rule"), str(args.get("name") or "")
        if what not in ("rule", "example", "fix", "setting", "limit"):
            raise ValueError("what is rule, example, fix, setting or limit.")
        if name not in builtin() and not cards.find(name, project_id):
            raise ValueError(f"There is no tool called {name}.")
        value = args.get("value")
        if what in ("rule", "example"):
            value = args.get("text") or value
        elif not isinstance(value, dict):
            raise ValueError({"fix": 'value is like {"find": "| head -{n}", "put": "", "keep_first": "{n}"}.', "limit": 'value is like {"name": "text", "value": 200}.',
                              "setting": 'value is like {"name": "PYTHONUTF8", "value": "1"}; name may also be seconds, cwd or PATH.'}[what])
        if not allowed:
            cards.may(what, opt)
        own = cards.find(name, project_id)
        if own and own[-1]["kind"] in ("recipe", "script"):
            project = own[-1]["project_id"]            # its card is where it was made
        return cards.add(name, what, value, why, project, who, failed)
    script = bool(args.get("code"))
    name = recipes.check_name(args.get("name"), builtin())
    if not allowed:
        cards.may("script" if script else "recipe", opt)
    about = " ".join(str(args.get("about") or "").split())[:300]
    if not about:
        raise ValueError("about: say in one sentence what it does.")
    card: dict = {"about": about, "inputs": {str(k): str(v) for k, v in (args.get("inputs") or {}).items()}}
    if script:
        card["file"] = recipes.write_script(base, name, str(args["code"]))
    else:
        command = str(args.get("command") or "").strip()
        if not command:
            raise ValueError("Give command (with {blanks} for what differs) or code.")
        card["command"] = command
        for blank in recipes.blanks(command):
            card["inputs"].setdefault(blank, "")
        for other in recipes.listing(project_id, opt):
            if other["card"].get("command") == command and other["name"] != name:
                return f"That is already there as {other['name']}."
    use = {k: worked[k] for k in ("env", "path", "seconds") if (worked or {}).get(k)}
    if (worked or {}).get("cwd"):
        use["cwd"] = str(worked["cwd"])
    if use:
        card["with"] = use
    old = cards.find(name, project_id)
    row = cards.save(name, "script" if script else "recipe", card, "changed" if old else "made", why, who, project)
    return f"{name} (version {row['version']}, {'this project' if project else 'every project'}): {about} Use it with the tool tool: op use, name {name}" + (
        f", inputs {json.dumps({k: '...' for k in card['inputs']})}." if card["inputs"] else ".")


def under(base: Path, opt, args: dict, project_id, folder: str) -> dict | None:
    """The command behind op use, or behind the test of op make. None = this op runs nothing."""
    if args.get("op") == "use":
        name = str(args.get("name") or "")
        if opt(f"tool.{name}") == "off":
            raise ValueError(f"{name} is switched off by the user.")
        call = recipes.call(base, mine(name, project_id)["card"], args.get("inputs") or {}, folder)
    elif args.get("op") == "make" and args.get("command"):
        call = recipes.call(base, {"command": str(args["command"])}, args.get("test") or {}, folder)
        extra = args.get("value") if isinstance(args.get("value"), dict) else {}
        call |= {k: extra[k] for k in ("env", "path", "cwd", "seconds") if extra.get(k)}          # kept with the recipe when it works
    else:
        return None
    return dict(call, why=args["why"]) if args.get("why") else call


def undo(args: dict, project_id) -> str:
    rows = cards.find(str(args.get("name") or ""), project_id)
    if not rows:
        raise ValueError("That tool has no card, so there is nothing to undo.")
    return cards.back(rows[-1]["id"], why=str(args.get("why") or ""), who="agent")


def near(text: str, rows: list[str]) -> bool:
    return any(alike.same(alike.parts(text), alike.parts(x)) for x in rows)
