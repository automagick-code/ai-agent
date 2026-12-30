"""THE PLANNER IN A CHAT: when a plan is made, who is asked for it, and how it is kept. Only while "Test run" is on (core/home.py; his word 12-25 19:50); core/stack_chat.py calls it.
The plan itself: core/plan_text.py (new), core/plan_change.py (changed), core/plan_walk.py (walked). Each question to the model has an empty chat of its own and a short thinking; the worker's chat stays as it is."""
from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

from . import approvals, gates, home, learn_program, live, pictures, plan_cards, plan_text, plan_walk, project_also, project_jobs, projects, role_cards, sendable, stack

THINK, MOST = 512, 12000
WORD = re.compile(r"\bplan(?:s|ne|ned|ning)?\b|\bstep[- ]by[- ]step\b|\bworkflow\b", re.I)
PARTS = re.compile(r"[,;\n]|\.\s|\b(?:and then|then|after that|afterwards|and also|and)\b", re.I)
SAID_NEW = re.compile(r"\b(?:(?:a |the )?new project|(?:make|turn) (?:this|it) (?:into )?(?:a|its own) (?:new )?project|(?:make|create|start|begin) a (?:new )?project)\b", re.I)
NAMED = re.compile(r"\s*(?:(?:called|named|with the name)\s+|:\s*|(?=[\"'\u201c]))[\"'\u201c]?(\w[\w .-]{0,38}?)(?=[\"'\u201d,;:!?\n]|\.(?:\s|$)|\s*$|\s(?:and|to|that|where|with|in|for|which|then)\b)", re.I)
SAID_IN = re.compile(r"\b(?:(?:in|for|to|use|open|on|with|of|continue|resume) (?:the |my )?project|(?:go on|continue|carry on|resume|keep going)(?: with| in| on)?(?: the| my)?(?: project)?) [\"'\u201c]?([\w][\w .-]{1,38})", re.I)
KEEP = re.compile(r"^\W*(?:yes\W+|ok(?:ay)?\W+|please\W+)*(?:keep|save) (?:it|this|that|the workflow|this workflow|the workflows|them)\b.{0,60}$", re.I | re.S)
CLOCK = re.compile(r"^\W*(?:(?:please|test|ok(?:ay)?|now|can you|could you)\W+)*(?:remind me|set (?:me )?(?:up )?(?:a |an )?(?:timer|reminder|alarm|check)|(?:in|after) (?:\d+|an?|one|two|five|ten) (?:minutes?|hours?)|every (?:\d+ )?(?:day|week|month|hour|minutes?|hours?|days?|morning|evening|night|monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b", re.I)
SHARED = "_workflows"
HERE = ("C:/Tools", os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("LOCALAPPDATA", "") + "/Programs")


def wanted(text: str) -> bool:
    """Is it worth a plan? He says so, or the wish has many parts. Research alone is no plan (his word, 14:44). The planner itself may still answer NO PLAN."""
    text = " ".join(pictures.words(text).split())
    if CLOCK.match(text) and len(text) < 400 and not WORD.search(text):      # the timer tool does it in one call (12-25 23:15: a plan with a program of its own came out)
        return False
    return bool(WORD.search(text)) or len(PARTS.findall(text)) >= 3 and len(text) > 80 or len(text) > 400


def ask(port: int, system: str, text: str, shape: dict | None = None, think: int = THINK, stop=live.stopped, seconds: float = 300) -> dict:
    """{"text", "think"}. No slot is named, so the server takes a free one and the worker's stays filled."""
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": pictures.for_planner(text)}], "stream": True, "max_tokens": MOST, "chat_template_kwargs": {"enable_thinking": True},
            "reasoning_budget_tokens": think, "reasoning_budget_message": "\n\nEnough. I write the answer now, with what I found out so far.\n"}
    if shape:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "plan", "schema": shape}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=sendable.body(body), headers={"Content-Type": "application/json"}, method="POST")
    said = {"text": "", "think": ""}
    with urllib.request.urlopen(request, timeout=seconds) as response:
        for raw in response:
            if stop():
                raise ValueError("stopped")
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:") and line != "data: [DONE]":
                delta = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
                said["text"] += delta.get("content") or ""
                said["think"] += delta.get("reasoning_content") or ""
    return said


def here(name: str) -> str:
    """Where a program stands on this PC, by its plain name; "" = not found."""
    found = shutil.which(name)
    if found or len(name) < 3:
        return found or ""
    for top in HERE:
        try:
            hit = next((p for p in Path(top).iterdir() if p.is_dir() and re.match(rf"{re.escape(name)}(?![a-z])", p.name, re.I)), None)
        except OSError:
            continue
        if hit:
            return str(hit)
    return ""


def every_flow(base) -> list[dict]:
    """All workflows there are, for the timers: {path, name, project, folder}."""
    out = []
    places = [(shared(base, False), "all projects", "")] + [(Path(p["root_path"]) / "workflows", p["name"], p["root_path"]) for p in projects.listing() if p["root_path"]]
    for folder, of, root in places:
        for p in sorted(folder.glob("*.md")) if folder and folder.is_dir() else ():
            out.append({"path": str(p), "name": p.stem, "project": of, "folder": root})
    return out


def flows(root, shared) -> str:
    """The workflows that are there, for the planner: their names and what they are for."""
    out = []
    for folder in (Path(root or ".") / "workflows", Path(shared) if shared else None):
        for p in sorted(folder.glob("*.md")) if folder and folder.is_dir() else ():
            try:
                first = next((x.strip("# ").strip() for x in p.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip("# ").strip()), "")
            except OSError:
                continue
            out.append(f"- {p}: {first[:120]}")
    return "\nWorkflows that are there already (USE them, do not work them out again):\n" + "\n".join(out[:30]) if out else ""


def folder_for(base, name: str, chat: str, trial: bool) -> str:
    """The project of this name with its folder; the chat belongs to it from now on."""
    known = next((p for p in projects.listing() if p["name"].lower() == name.lower()), None)
    if known and known["root_path"] and home.is_test(base, known["root_path"]) != bool(trial):      # one of a test run and a real one never share a folder
        if trial:
            name = f"{name} test"
            known = next((p for p in projects.listing() if p["name"].lower() == name.lower()), None)
        else:
            projects.rename(known["id"], f"{known['name']} test")
            known = None
    folder = known["root_path"] if known and known["root_path"] else home.project(base, name, trial)
    if not folder:
        return ""
    id_ = projects.find_or_make(name, str(folder))
    projects.OfChat(base, chat, None)._keep(id_)
    return str(folder)


def on(access) -> bool:
    return bool(access.trial or access.opt("plan.where") == "always")


def said_new(text: str) -> tuple[bool, str]:
    """He says that it is a new project, and its name when he gives one."""
    m = SAID_NEW.search(text)
    name = NAMED.match(text, m.end()) if m else None
    return bool(m), name[1].strip() if name else ""


def begin_with(app, port: int, access, chat: str, job: str, collecting: bool = False):
    """Before the work begins, a generator: is it a project, his or one the planner thinks of, and what is the plan? Returns the plan's text or "". collecting: he fills the roadmap, only the project counts (core/roadmap_chat.py)."""
    beside = project_also.heard(app.base, chat, job)
    if project_jobs.has_job(app.base, chat):
        return ""
    (new, called), old = said_new(job), SAID_IN.search(job)
    known = projects.get(projects._chats(app.base).get(chat))
    if not called and old and not beside and (p := max((p for p in projects.listing() if (access.trial or not home.is_test(app.base, p["root_path"])) and old[1].lower().startswith(p["name"].lower())), key=lambda p: len(p["name"]), default=None)):
        projects.OfChat(app.base, chat, None)._keep(p["id"])
        known = p
    if known and not called:
        if not collecting:
            project_jobs.go_on(app.base, chat, job)
        return ""                                     # the plan is made when the work begins (Planner.begin)
    if called:                                        # he said it: nobody asks
        folder_for(app.base, called, chat, access.trial)
        return ""
    if collecting or learn_program.asked(job):                      # its steps are fixed (core/learn_program.py)
        return ""
    if not on(access) or not (new or wanted(job)):  # the planner itself: only in a test run
        return ""
    try:
        got = yield from live.call("Making a plan", ask, port, plan_text.system(f"The PC runs {'Windows' if os.name == 'nt' else 'Linux'}. The worker can read and write files, run commands and Python, search and read the web, and has a clock for timers."
                                                                               + flows(access.roots[0], shared(app.base, access.trial)) + (WANTS + told if (told := role_cards.told(app.base, "planning", projects._chats(app.base).get(chat))) else "")), job)
    except (OSError, ValueError):
        return ""
    name, way = plan_text.project(got["text"]), access.opt("plan.project")
    if new and not name:
        name = " ".join(job.split()[:4])
    if name and (new or way == "make"):
        folder_for(app.base, name, chat, access.trial)
    elif name and way == "ask":
        yes = yield from approvals.wait({"summary": f"Make this a project called \"{name}\"?", "detail": f"It gets a folder of its own ({home.work(app.base, access.trial)}{os.sep}{name}), and its files and workflows stay together there.\n"
                                         "Deny: the job is done without a project. You can always say \"new project called ...\" yourself.", "wait": 120})
        if yes is True:
            folder_for(app.base, name, chat, access.trial)
    return re.sub(re.escape(str(access.roots[0])) + r"[\\/]", "", got["text"], flags=re.I)      # the job may have a folder of its own now: names without the old one before them


def shared(base, trial: bool):
    place = home.work(base, trial)
    return place / SHARED if place else None


def root_of(base, chat: str, access) -> str:
    """The folder a chat works in: that of its project, when it is one of the agent's own (not a folder of his somewhere else)."""
    folder, place = (projects.get(projects._chats(base).get(chat)) or {}).get("root_path"), [w for w in (home.work(base), home.work(base, True)) if w]      # a chat that began in a test run stays in its test folder, also when he has gone live
    ok = folder and any(w.resolve() in Path(folder).resolve().parents for w in place) and Path(folder).is_dir()
    return str(Path(folder).resolve() if ok else access.roots[0])


def keep(base, root, trial: bool, job: str) -> str:
    """"keep it", said after a job: its workflows count for every project from now on. "" = he meant something else."""
    source, there = Path(root) / "workflows", shared(base, trial)
    if not KEEP.match(job) or not there or not source.is_dir():
        return ""
    done = []
    for p in sorted(source.glob("*.md")):
        there.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, there / p.name)
        done.append(p.name)
    return f"Kept for all projects: {', '.join(done)} (in {there})." if done else ""


WANTS = "\nWhat the user wants of every plan: "


class Planner:
    """One for each chat. port: of the loaded model."""

    def __init__(self, port: int, root: str, keep=None, shared=None, small: bool = True, ready: str = "", first_red: bool = False, later_red: bool = False, told: str = "") -> None:
        """told: his words for the role Planning (core/role_cards.py). shared: the folder of the workflows that count for every project. ready: the plan's text, when it was asked for before the work began (begin_with)."""
        self.port, self.root, self.keep, self.shared, self.small, self.ready = port, root, keep, Path(shared) if shared else None, small, ready
        self.first_red, self.later_red = first_red, later_red      # he wants to look: at the plan, at steps that come later
        self.gates = gates.Gates(here)
        self.gates.put_in = small
        self.known = f"The PC runs {'Windows' if os.name == 'nt' else 'Linux'}. The worker can read and write files, run commands and Python, search and read the web, and has a clock for timers. The job's folder is made already and the worker is in it: no step for that.{flows(root, shared)}{WANTS + told if told else ''}"

    def _ask(self, system: str, text: str, shape: dict) -> dict:
        live.say("Looking whether the plan still fits")
        got = ask(self.port, system, text, shape)
        self._note(f"## {text.split('WHAT HAPPENED', 1)[-1].strip()[:600]}\n\nTHOUGHT: {got['think']}\n\nSAYS: {got['text']}\n")
        live.say("")
        return sendable.mended(json.loads(got["text"]))

    def _note(self, text: str) -> None:
        if self.keep:
            try:
                Path(self.keep).mkdir(parents=True, exist_ok=True)
                with (Path(self.keep) / "planner.md").open("a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError:
                pass

    def begin(self, s) -> str:
        """A new wish of his: "" = it goes without a plan, else what is written under his message for the worker."""
        node = s.here
        if s.walk or s.over or not node or node["parent"] or s.kids(node) or node.get("asked_plan") or not (self.ready or wanted(node["what"])):
            return ""
        node["asked_plan"] = True
        live.say("Making a plan")
        try:
            got = {"text": self.ready, "think": "(asked before the work began)"} if self.ready else ask(self.port, plan_text.system(self.known), node["what"])
            self.ready = ""
        except (OSError, ValueError) as exc:          # no plan is no reason not to work
            s.event(f"PLANNER: no plan ({type(exc).__name__}: {exc})")
            return ""
        finally:
            live.say("")
        self._note(f"## THE PLAN for: {node['what'][:600]}\n\nTHOUGHT: {got['think']}\n\n{got['text']}\n")
        plan = plan_text.plan(got["text"], node["what"])
        if sum(len(g["cards"]) for g in plan["goals"]) < 2:
            return ""                                 # NO PLAN, or one step: the job itself
        plan_walk.Walk(s, plan, self._ask, self.known, self.gates, self.small)
        s.walk.red = self.later_red
        if self.first_red:
            (s.get(s.here["parent"]) if s.here.get("part") else s.here)["hold"] = True
        return plan_cards.start(s)

    def again(self, s, kept: dict | None) -> None:
        """The app was started again: the plan goes on where it stood."""
        if kept and s.nodes:
            if w := plan_walk.Walk.back(s, kept, self._ask, self.known, self.gates, self.small):
                w.red = self.later_red

    # ---------- the gates ----------
    def before(self, s, name: str, args: dict) -> str:
        self.gates.wish = f"{s.nodes[0]['what']} {(s.here or {}).get('what') or ''}" if s.nodes else ""
        self.gates.put_in = self.small and not (s.walk and s.walk.had("get_ready"))      # the steps of an install come once in a job
        said = self.gates.before(name, args, s.walk.kind(s.here)) if s.walk else ""
        if said.startswith("STEPS: "):                # an install on the way: is it here, install, read its help
            what = said[7:]
            s.event(f"GATE: small steps for {what}")
            return f"NOT RUN yet. The app put its small steps in first, then you come back here.\n{s.walk.between(f'Get {what} ready', 'get_ready')}"
        if said:
            s.event(f"GATE: {stack.cut(said, 200)}")
        return said

    def after(self, s, name: str, args: dict, got: str) -> str:
        """Behind the answer: a fix goes into the workflow at once, not at the end of a step that may never end."""
        if not s.walk:
            return ""
        self.gates.after(name, args, got)
        flows = sorted(p.name for p in Path(self.root).glob("workflows/*.md")) if self.root else []
        fixes = self.gates.fixes
        if flows and fixes and not fixes[-1].startswith("(told) "):
            said, fixes[-1] = fixes[-1], "(told) " + fixes[-1]
            return f"\n[That worked after it had failed. Does it belong to a workflow (workflows/{', '.join(flows)})? Then write it in there now, before anything else: {said}]"
        return ""

    def offer(self, s) -> str:
        """At the end of a job: a workflow that was made here, or used, and is not kept for all projects yet. Said once, he decides."""
        if not s.over or not s.walk or not self.root or not self.shared:
            return ""
        new = [p for p in sorted((Path(self.root) / "workflows").glob("*.md")) if not (self.shared / p.name).is_file() or (self.shared / p.name).read_bytes() != p.read_bytes()]
        done = [c for g in s.walk.plan["goals"] for c in g.get("cards") or [] if c.get("state") == "done"]
        if not new or not (any(c["card"] == "workflow" for c in done) or sum("workflow" in f"{c['card']} {plan_cards.words(c)}".lower() for c in done) >= 2):      # a workflow step ends with following it on a second thing
            return ""
        return f"\n\nThe workflow {', '.join(p.name for p in new)} worked here. Write \"keep it\" and it is there for all your projects."
