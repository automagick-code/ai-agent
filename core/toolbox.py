"""The "tool" tool: find, look at, use, make, change and undo tools. One tool instead of nine, to keep the list short."""
from __future__ import annotations

import json
from pathlib import Path

from . import alike, asked, cards, options, recipes

NOT_MADE = ("Nothing was made: the user does not want a tool here. This is no fault and nothing is missing. "
             "Do the job itself, with the tools and commands you have, and do not ask for one again.")


def builtin() -> dict[str, str]:
    from .agent_tools import SPECS
    return {s["function"]["name"]: s["function"]["description"] for _a, s in SPECS}


def state(opt, name: str, project_id=None, said=(), chat: str = "") -> str:
    """on, ask or off. What the model made is off, unless he switched it on, names it in this chat (said = his messages), or had it made here."""
    now = opt(f"tool.{name}")
    if now != options.NAMED:
        return now
    here = chat and any(r["card"].get("chat") == chat for r in cards.find(name, project_id))
    return "on" if here or asked.names(name, said) else "off"


def find(opt, project_id, text: str, said=(), chat: str = "") -> str:
    words, out = alike.words(text), []
    every = recipes.listing(project_id)
    rows = [r for r in every if state(opt, r["name"], project_id, said, chat) != "off"]
    fits = lambda r: not words or words & alike.words(recipes.line(r).replace("_", " "))      # noqa: E731
    out += ["- " + recipes.line(r) for r in rows if fits(r)]
    off = [r["name"] for r in every if r not in rows and fits(r)][:20]
    more = f"\nSwitched off, only the user can say that one of these is to be used: {', '.join(off)}." if off else ""
    for name, about in builtin().items():
        if words and words & alike.words(f"{name.replace('_', ' ')} {about}"):
            out.append(f"- {name} [built in]: {about[:160]}" + (" (switched off by the user)" if opt(f"tool.{name}") == "off" else ""))
    if not out:
        return ("Nothing fits. " if words else "No recipes or scripts yet. ") + ("All of your own: " + ", ".join(r["name"] for r in rows) if rows else "Do the job with the built-in tools.") + more
    return "\n".join(out[:40]) + "\nRun your own tools with op use, name and inputs." + more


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


def change(base: Path, opt, args: dict, project_id, folder: str = "", worked: dict | None = None, who: str = "agent", chat: str = "") -> str:
    """op make and op change. worked: the call that just worked (then a recipe needs no test)."""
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
        if who != "user" and not opt("learn.on"):
            raise ValueError("The user has switched off learning on the Tools page, so the cards stay as they are.")
        own = cards.find(name, project_id)
        if own and own[-1]["kind"] in ("recipe", "script"):
            project = own[-1]["project_id"]            # its card is where it was made
        return cards.add(name, what, value, why, project, who)
    script = bool(args.get("code"))
    name = recipes.check_name(args.get("name"), builtin())
    about = " ".join(str(args.get("about") or "").split())[:300]
    if not about:
        raise ValueError("about: say in one sentence what it does.")
    card: dict = {"about": about, "inputs": {str(k): str(v) for k, v in (args.get("inputs") or {}).items()}}
    if script:
        from . import tool_door                       # it needs recipes, and this file
        tool_door.check(base, str(args["code"]))
        card["file"] = recipes.write_script(base, name, tool_door.ready(str(args["code"])))
    else:
        command = str(args.get("command") or "").strip()
        if not command:
            raise ValueError("Give command (with {blanks} for what differs) or code.")
        card["command"] = command
        for blank in recipes.blanks(command):
            card["inputs"].setdefault(blank, "")
        for other in recipes.listing(project_id):
            if other["card"].get("command") == command and other["name"] != name:
                return f"That is already there as {other['name']}."
    use = {k: worked[k] for k in ("env", "path", "seconds") if (worked or {}).get(k)}
    if (worked or {}).get("cwd"):
        use["cwd"] = str(worked["cwd"])
    if use:
        card["with"] = use
    if chat:
        card["chat"] = chat                           # it is on in the chat it was made for, off in the others
    old = cards.find(name, project_id)
    row = cards.save(name, "script" if script else "recipe", card, "changed" if old else "made", why, who, project)
    return f"{name} (version {row['version']}, {'this project' if project else 'every project'}): {about} Use it with the tool tool: op use, name {name}" + (
        f", inputs {json.dumps({k: '...' for k in card['inputs']})}." if card["inputs"] else ".")


def question(args: dict, more: dict | None, wait) -> dict:
    """Allow or Deny for a tool he did not ask for. more: the question his switches have about its command; one box is enough. No answer = it is not made."""
    name, about = recipes.check_name(args.get("name"), builtin()), " ".join(str(args.get("about") or "").split())[:300]
    if not about or not (args.get("code") or args.get("command")):
        raise ValueError("Give about (one sentence: what it does) and command or code.")
    return {"summary": f"The model wants to make a tool called {name}: {about}" + (f" ({more['summary']})" if more else ""), "detail": str(args.get("code") or args.get("command"))[:3000],
            "wait": wait, "no": NOT_MADE}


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
