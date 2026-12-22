"""The driver's checks on what the model says it did (12-21, bugs found with the stand-in): nothing changed is never "done", a test for a
bug must fail before the fix, "it is already right" is a way out that is checked, a sample of another program's output is a real one,
and the facts under the answer compare files with the start of the job. Mixed into Driver; words for the model stay short and true."""
from __future__ import annotations

import re
from pathlib import Path

from .. import projcmds, projects, recycle, tasktree
from ..policy import NotRun
from . import already, asks, before, clauses, flows, jobs, kinds, samples, store, trials, view

SHOWS = "Write a test that shows the problem"          # the step whose test must fail on the code as it is
NEW_TESTS = "Write tests for the new feature"
PROOF_ROUNDS = 2                                       # how often a test that shows nothing goes back
FILE_TOOLS = ("read_file", "write_file", "edit_file", "delete", "list_folder")
START = "START CHECK FAILED"
OLD = "THE OLD TESTS FAIL"


class Truth:
    def _doubt(self, name: str, ok: bool, out: str) -> tuple[bool, str]:
        """The app's own extra checks (does it start, was something left behind) may stop a job once. When only such a check still fails after a fix, and
        the project's tests pass, the check may be the one that is wrong: it becomes a note for the user (12-21 task habits: a broken check of the
        app made the model take right code apart for 20 minutes; the model had said so, and nobody listened)."""
        extra = next((x for x in (START, "LEFT BEHIND", OLD) if x in out), "")
        if ok or not extra or name not in ("tests", "made"):
            return ok, out
        own = out.split(extra, 1)[0]                  # what the real tests said, before the app's own check
        if name == "tests" and (trials.failing(own) or "FAILED (" in own or not re.search(r"^exit code 0\b", own, re.M)):
            return ok, out
        st = self._dstate()
        met = st.setdefault("doubt", {})
        met[extra] = met.get(extra, 0) + 1
        said = " ".join(out[out.index(extra):].splitlines()[0].split())[:300]
        if met[extra] < 2:
            self._dsave(st)
            return ok, out
        if said not in st.setdefault("doubted", []):
            st["doubted"].append(said)
        self._dsave(st)
        return True, own + f"\nThe project's tests pass. An extra check of the app still objects after a fix; it may be wrong, so it does not stop the job: {said.replace(START, 'start check')}"

    # ---------- paths ----------
    def _abs(self, path: str) -> str:
        """A path as the job means it: relative ones start in the job's folder (what look shows), not in the app's first folder."""
        p, root = Path(str(path or "").strip().strip('"')), self._proot()
        if not str(path or "").strip() or p.is_absolute() or not root or str(path).startswith("~"):
            return str(path or "")
        here, top = Path(root) / p, projects.folder(self.lt)
        if not here.exists() and top and (Path(top) / p).exists():
            return str(Path(top) / p)
        if not here.parent.exists() and top and (Path(top) / p).parent.exists() and Path(top) != Path(root):
            return str(Path(top) / p)
        return str(here)

    def _rel(self, path: str) -> str:
        try:
            return Path(path).resolve().relative_to(Path(self._proot()).resolve()).as_posix()
        except (ValueError, OSError):
            return str(path)

    # ---------- before a tool runs ----------
    def _before_file(self, name: str, args: dict) -> None:
        """Every file tool of a driven job: the right folder, the right step, and how the file was is kept."""
        now = self.now()
        if not self.mine or not now or name not in FILE_TOOLS or not args.get("path"):
            return
        args["path"] = self._abs(args["path"])
        if name in ("write_file", "edit_file") and self._shows_bug(now) and not asks.tests_written([args["path"]]):
            raise NotRun(f"Not run: this step only writes the test. The code stays as it is until the test has shown the problem; the fix of "
                         f"{Path(args['path']).name} is the next step. Write the test in the tests folder, then call done.")
        if name == "delete":
            why = self._may_delete(args["path"])
            if why:
                raise NotRun(why)
        if name in ("write_file", "edit_file", "delete") and now["kind"] in ("change", "write"):
            before.note(self.lt.goal_id, args["path"])

    def _asks_delete(self) -> bool:
        text = store.message(self.lt.goal_id) if self.mine else self.message
        return bool(clauses.deletes(text) or re.search(r"\b(?:delete|remove|get rid of|throw away)\b[^.\n]{0,60}\b(?:files?|folders?|director(?:y|ies))\b", text or "", re.I))

    def _may_delete(self, path: str) -> str:
        """Only what the user named, what belongs to it (its test), or what this job made itself."""
        text, name = (store.message(self.lt.goal_id) or "").lower(), Path(path).name.lower()
        stem = re.sub(r"^test_|_test$", "", Path(path).stem.lower())
        if name in text or (len(stem) > 2 and stem in text and re.search(r"\b(?:delete|remove|get rid of|throw away|rename|move)\b", text)):
            return ""
        if before.state(self.lt.goal_id).get(str(Path(path).resolve())) == "new":
            return ""
        return f"Not run: the user did not ask to delete {Path(path).name}. Leave it; say in done if you think it should go."

    # ---------- places named in words ----------
    @staticmethod
    def _says_nothing(answer: str) -> bool:
        return bool(re.search(r"\b(?:nothing|not found|no such|none|nowhere|no (?:\w+ ){0,3}(?:found|places?|files?|code|match\w*|e-?mails?)|(?:does|do|is|are|did|could|can)(?:n'?t| not)|not (?:there|in)|cannot|empty)\b",
                              str(answer or ""), re.I))

    def _places_in(self, answer: str, step: int) -> list[dict]:
        """"save() in shelf/persist.py line 17 swaps ..." -> the place, checked against the file."""
        out = []
        for m in re.finditer(r"([\w./\\:-]*[\w-]+\.\w{1,5})\b`?(?:\s*[:(,]?\s*(?:at |on |in )?(?:lines?\s*)?(\d{1,6}))?", str(answer or "")):
            full = self._full_path(m[1])
            if not full or any(p["file"] == full and p["line"] == int(m[2] or 0) for p in out):
                continue
            count = len(Path(full).read_text(encoding="utf-8", errors="replace").splitlines())
            line = int(m[2] or 0)
            around = answer[max(0, answer.rfind(".", 0, m.start()) + 1):m.end() + 120].strip()
            out.append({"file": full, "line": line if line <= count else 0, "what": " ".join(around.split())[:200], "step": step})
        return out[:8]

    # ---------- running the tests quietly ----------
    def _try_tests(self) -> tuple[bool, str]:
        """The project's tests, outside the plan. (ok, output); files they leave behind go to the recycle bin."""
        entry = self._commands().get("tests")
        if not entry:
            return True, ""
        had = self._files()
        ok, out = projcmds.run(entry)
        self._sweep(had)
        return ok, out

    def _sweep(self, had: set[str]) -> tuple[list[str], list[str]]:
        """(files that came, those the app removed again)."""
        left, gone = sorted(self._files() - had), []
        for rel in left:
            try:
                recycle.recycle(Path(self._proot()) / rel)
                gone.append(rel)
            except OSError:
                pass
        return left, gone

    # ---------- a test that shows a bug ----------
    def _shows_bug(self, step: dict) -> bool:
        return step["kind"] == "write" and str(step["title"]).startswith(SHOWS)

    def _proves(self, now: dict, answer: str) -> tuple[str, str]:
        """done in the step "write a test that shows the problem": the app runs it on the broken code. Returns (line for the model, sure)."""
        st = self._dstate()
        files = [Path(p).name for p in self._edited() if asks.tests_written([p])]
        if not files or "tests" not in self._commands():
            return "", "high" if files else "unverified"
        name = ", ".join(dict.fromkeys(files))
        ok, out = self._try_tests()
        new = {t: how for t, how in trials.failing(out).items() if t not in (st.get("failing") or [])}
        if not ok and not new and not st.get("failing"):
            new = {name: "FAIL"}                      # a runner whose names are not known: all passed before, now it fails
        st["proof_rounds"] = int(st.get("proof_rounds", 0)) + 1
        self._dsave(st)
        again = st["proof_rounds"] <= PROOF_ROUNDS
        broken = [t for t, how in new.items() if how == "BROKEN"]
        if broken and again:
            why = next((l.strip() for l in out.splitlines() if re.match(r"\s*\w*(?:Error|Exception)\b.*:", l)), "")
            raise NotRun(f"The app ran your new test: it cannot be loaded ({why[:200]}). That does not show the problem. Correct {name}, then call done again.")
        if new and not broken:
            return (f"The app ran the new test on the code as it is now: it fails, as it should ({', '.join(list(new)[:4])}). The fix comes next.", "high")
        if again:
            raise NotRun(f"The app ran your new test ({name}) on the code as it is now, and it passes. So it does not show the problem yet. Compare it with what "
                         "the user describes: the same action, and the result the user wants (not the wrong one the code gives now). Change the test so that "
                         "it fails now, then call done. If the problem is really not there: done with already_right true and the places you checked.")
        st["unproven"] = name
        self._dsave(st)
        return (f"UNPROVEN: {name} " + ("cannot be loaded" if broken else "passes on the code before the fix") + ", so it does not show the problem. The app goes on; "
                "say so to the user.", "unverified")

    # ---------- "it is already right" ----------
    def _already(self, now: dict, args: dict, answer: str, good: list[dict]) -> str:
        """The model says nothing has to change. "" = it does not say so. Checked: places in files that are there, and the tests pass."""
        said = args.get("already_right") is True
        if not said and now["kind"] in ("change", "write") and not kinds.enough(now["kind"], store.calls(now["id"])):
            said = bool(already.says(answer)) and not self._done_earlier(now, answer, good)
        if not said or now["kind"] not in ("find", "understand", "decide", "change", "write") or self._dstate().get("web"):
            return ""
        job = self._job_of(now)
        if job not in ("fix", "change", "feature", "create", "transform", "plan"):
            return ""
        if now["kind"] in ("change", "write") and kinds.enough(now["kind"], store.calls(now["id"])):
            return ""                                 # it did change something: an ordinary done
        named = [n for n in re.findall(r"[\w./\\-]+\.\w{1,5}\b", answer) if self._full_path(n)]
        few = store.refuse(now["id"]) <= int(self.opt("plan.no"))
        wanted = next((f for f in asks.files(store.message(self.lt.goal_id)) if f in now["title"]), "") if now["kind"] == "write" else ""
        if wanted and not self._full_path(wanted):
            if few:
                raise NotRun(f"{wanted} is not there, so it cannot be right already. Write it with write_file, then call done.")
            return ""
        if not good and not named and not wanted:
            if few:
                raise NotRun("If nothing has to change, say where you saw that: call done again with already_right true and items (file, line, what is there). "
                             "If something has to change, change it first.")
            return ""
        ok, out = self._try_tests() if job in ("fix", "change", "feature") and not self._edited() else (True, "")
        if not ok:
            bad = ", ".join(list(trials.failing(out))[:5]) or "see the test run above"
            if few:
                raise NotRun(f"It is not all right yet: the tests fail now ({bad}). Find and fix the cause, or call stuck with what is in the way.")
            return ""
        places = "\n".join(f"- {g['file']}" + (f" line {g['line']}" if g["line"] else "") + f": {g['what']}" for g in good)
        self.close(now, f"ALREADY RIGHT, nothing changed: {answer}" + (f"\n{places}" if places else ""), "", "high")
        st = self._dstate()
        st.setdefault("already", []).append(now["n"])
        st.setdefault("found", []).extend(good)
        self._dsave(st)
        if now["kind"] != "write" and not str(now["title"]).startswith(asks.ALSO) or self._shows_bug(now):
            self._drop_built_on(now, st)
        tasktree.advance(self.lt.goal_id)
        nxt = self.now()
        return "Noted: already right, nothing to change there" + (" (the tests pass too)" if out else "") + ". " + (
            f"The app dropped the steps that would have changed it. NOW: step {nxt['n']} ({nxt['kind']}): {nxt['title']}" if nxt else
            "All steps are done. Write the answer to the user now: say that nothing had to change, and why (the places you checked).")

    def _drop_built_on(self, now: dict, st: dict) -> None:
        """The steps that only make sense if something was wrong. Files, tests and other changes the user asked for stay."""
        text, part = store.message(self.lt.goal_id) or "", (st.get("of") or {}).get(str(now["id"]))
        keeps_tests = asks.wants_tests(text) and not flows.wants_test(text)
        for s in self.steps():
            if s["done"] or (st.get("of") or {}).get(str(s["id"])) != part:
                continue
            title = str(s["title"])
            goes = (s["kind"] in ("change", "decide", "understand", "find") and not title.startswith(asks.ALSO)) or self._shows_bug(s) or (
                title.startswith(NEW_TESTS) and not keeps_tests)
            if goes:
                store.close(s, store.DROPPED + "it is already right", "", "dropped")
        left = [s for s in self.steps() if not s["done"]]
        if not self._edited() and not any(s["kind"] in ("change", "write") for s in left):
            for s in left:                            # nothing changes any more: no second test run
                if st.get("app", {}).get(str(s["id"]), "").startswith("tests"):
                    store.close(s, store.DROPPED + "nothing was changed", "", "dropped")

    # ---------- what a finished change or write step leaves ----------
    def _other_file(self, now: dict) -> str:
        """"Also asked for: bump the version in shelf/__init__.py", and only other files were edited: the file it names, or ""."""
        if not str(now["title"]).startswith(asks.ALSO):
            return ""
        named = [n for n in flows.named(now["title"]) if self._full_path(n)]
        edited = [str(e).replace("\\", "/").lower() for e in self._edited()]
        return named[0] if named and not any(e.endswith(n.replace("\\", "/").lower()) for n in named for e in edited) else ""

    def _loose_ends(self, now: dict) -> None:
        """A new constant nobody reads: something planned was forgotten (a habit of the local model). Said once per name."""
        st = self._dstate()
        told = st.get("unused", [])
        for path in dict.fromkeys(str(c["what"]).strip() for c in store.calls(now["id"]) if c["ok"] and c["tool"] in ("write_file", "edit_file")):
            full = self._full_path(path)
            if not full.lower().endswith(".py") or asks.tests_written([path]):
                continue
            fresh = [(n, line) for n, line in trials.unused(full, before.text(self.lt.goal_id, full), self._proot()) if n not in told]
            if fresh:
                st["unused"] = told + [n for n, _ in fresh]
                self._dsave(st)
                names = ", ".join(f"{n} (line {line})" for n, line in fresh[:4])
                raise NotRun(f"[check] {names} in {Path(full).name} is defined and never used. Is something you planned missing? If yes, add it now. "
                             "If not, remove the line or leave it, and call done again.")

    def _old_tests(self) -> str:
        """12-21 bench reserve: a new feature made an argument of an existing function required, and the model changed the old test to fit; all green,
        but every old caller breaks. The test files this job changed are run as they were before, on a copy of the project. "" = fine."""
        import shutil
        import tempfile
        st, root = self._dstate(), self._proot()
        if st.get("flow") not in ("feature", "pieces") or not root or not Path(root).is_dir():
            return ""
        old = {p: before.text(self.lt.goal_id, p) for p, how in before.state(self.lt.goal_id).items() if how == "changed" and p.endswith(".py") and asks.tests_written([p])}
        old = {p: t for p, t in old.items() if t}
        entry = self._commands().get("tests")
        if not old or not entry or not entry.get("command"):
            return ""
        top = Path(root).resolve()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            copy = Path(folder) / top.name
            try:
                shutil.copytree(top, copy, ignore=shutil.ignore_patterns("__pycache__", ".git", "node_modules", ".venv", "venv", "*.db", "*.zip", "*.gguf"))
                for path, text in old.items():
                    (copy / Path(path).resolve().relative_to(top)).write_text(text, encoding="utf-8")
            except (OSError, ValueError, shutil.Error):
                return ""
            there = lambda x: str(x).replace(str(top), str(copy)).replace(str(root), str(copy))   # noqa: E731
            cmd = [there(x) for x in entry["command"]] if isinstance(entry["command"], list) else there(entry["command"])
            ok, out = projcmds.run(dict(entry, command=cmd, cwd=str(copy)), [], 120)
        lost = trials.failing(out)
        if ok or not lost:
            return ""
        why = next((l.strip() for l in out.splitlines() if re.match(r"\w*(?:Error|Exception)\b.*:", l.strip())), "")
        return (f"{OLD}: with the tests as they were before this job, {', '.join(list(lost)[:5])} fail{'s' if len(lost) == 1 else ''} now" + (f" ({why[:200]})" if why else "")
                + ". You changed an existing test to fit new behaviour. Code that already uses this would break the same way: keep the old way of calling it working (a default value for a new "
                  "argument) and put the old test back as it was. Only if the user asked for this change, leave it and say so.")

    def _started(self) -> str:
        """The scripts this job made, started once by the app. "" = fine."""
        out = []
        for path, how in before.state(self.lt.goal_id).items():
            if how != "new" or not path.lower().endswith(".py") or asks.tests_written([path]) or Path(path).name == "__init__.py":
                continue
            if "__main__" not in Path(path).read_text(encoding="utf-8", errors="replace") and self._dstate().get("flow") not in ("create", "transform"):
                continue
            wrong = trials.start(path, self._proot())
            if wrong:
                out.append(f"{START}: python {self._rel(path)} does not start: {wrong}")
        return "\n".join(out)

    # ---------- a real sample of another program's output ----------
    def _sample_of(self, step: dict | None) -> str:
        return (self._dstate().get("rules", {}).get(str(step["id"]), {}) or {}).get("sample", "") if step else ""

    def _keep_sample(self, now: dict, name: str) -> str:
        """done in the sample step: what really came back is kept, not what the model writes about it. Returns how sure."""
        good = [c for c in store.calls(now["id"]) if c["ok"] and c["tool"] in ("run_command", "web_fetch", "read_file", "web_search")]
        runs = [c for c in good if c["tool"] == "run_command"] or [c for c in good if c["tool"] != "web_search"] or good
        if not runs:
            if store.refuse(now["id"]) <= int(self.opt("plan.no")):
                raise NotRun(f"No real output of {name} was seen in this step. Run {name} with run_command (only reading). If it is not on this PC, open its documentation "
                             "with web_fetch and find an example of its output. Do not make one up.")
            st = self._dstate()
            st.setdefault("facts", []).append(f"No real output of {name} could be had here. Write the code and the tests so that this is said plainly (a comment: \"sample "
                                              "not checked against the real program\"), and tell the user.")
            st["no_sample"] = name
            self._dsave(st)
            return "unverified"
        raws, st = view.raws(self.history), self._dstate()
        st["samples"] = [{"program": name, "what": f"{c['tool']} {c['what']}"[:200], "text": samples.body(raws.get(c["number"], ""))[:3500]} for c in runs[-2:]]
        self._dsave(st)
        return "high"

    # ---------- a follow-up in the same chat ----------
    def _more_asks(self, reply: str) -> None:
        """"tagged, and also update the README": what the answer to a question asks on top gets its step (12-21: it was lost)."""
        new = [("write", f"Write {f} as the user asked") for f in asks.files(reply)]
        parts = clauses.split(reply)
        new = [("change", asks.also(p["text"])) for p in parts if clauses._own(p) and not reply.strip().lower().startswith(p["text"][:20].lower())] + new
        titles = " ".join(str(s["title"]) for s in self.steps() if not s["done"])
        new = [(k, t) for k, t in new if t not in titles]
        if not new:
            return
        after = next((s for s in reversed(self.steps()) if not s["done"] and s["kind"] in ("change", "write")), None)
        for kind, title in reversed(new) if after else new:
            store.add(self.lt.goal_id, kind, title, after=after)
        store.amend(self.lt.goal_id, reply)

    def _put_back(self) -> tuple[bool, str]:
        """The app itself takes back what the last job of this chat changed."""
        goal = (self._dstate().get("follows") or {}).get("goal")
        for r in before.rows(goal):
            before.note(self.lt.goal_id, r["path"])
        done, left = before.put_back(goal, lambda p: recycle.recycle(Path(p)))
        lines = [f"- {x}" for x in done] + [f"- NOT put back: {x}" for x in left]
        return bool(done) or not left, "Put back by the app:\n" + ("\n".join(lines) or "- nothing: the files are as they were before that job already")

    # ---------- the end ----------
    def _not_done(self) -> list[str]:
        """What the message asked for and the files do not show, in words for the user."""
        text = store.message(self.lt.goal_id) or ""
        st = self._dstate()
        if st.get("flow") in ("app", "communicate", "operate", "") or st.get("missing"):
            return []
        out = [str(s["title"])[len(asks.ALSO):] for s in self.steps() if str(s["title"]).startswith(asks.ALSO) and (not s["done"] or s["sure"] == "unverified")]
        edited, hands = self._edited(), jobs.planner.hands_off(text)
        if not hands:
            out += [f"write {f}" for f in asks.missing(text, self._proot(), edited) if not self._already_there(f)]
            out += [f"delete {f}" for f in clauses.deletes(text) if self._full_path(f)]
            if asks.wants_tests(text) and not asks.tests_written(edited) and not self._already_there("test"):
                out.append("a test")
        return list(dict.fromkeys(out))

    def _already_there(self, name: str) -> bool:
        return any(name.lower() in (str(s["title"]) + str(s["answer"])).lower() for s in self.steps() if s["kind"] == "write" and str(s["answer"] or "").startswith("ALREADY RIGHT"))

    def _file_facts(self) -> list[str]:
        """Files against their state at the start of the job."""
        now = before.state(self.lt.goal_id)
        by = {how: [self._rel(p) for p, h in now.items() if h == how] for how in ("changed", "new", "deleted", "same")}
        same = [self._rel(r["path"]) for r in before.rows(self.lt.goal_id) if r["there"] and now.get(r["path"]) == "same" and self._touched(r["path"])]
        lines = []
        before.ended(self.lt.goal_id)
        if self._dstate().get("flow") == "putback":
            put = by["changed"] + by["new"] + by["deleted"]
            return ["Put back as before the last job: " + (", ".join(put[:12]) or "nothing had to be put back")]
        if by["changed"] or by["new"]:
            lines.append("Files changed: " + ", ".join((by["changed"] + [f"{n} (new)" for n in by["new"]])[:12]))
        if by["deleted"]:
            lines.append("Files deleted (they can be put back): " + ", ".join(by["deleted"][:12]))
        if same:
            lines.append("Changed and then put back as it was, so NOT changed: " + ", ".join(same[:12]))
        code = [n for n in by["changed"] + by["new"] + by["deleted"] if not asks.tests_written([n])]
        if self._dstate().get("flow") == "fix" and (by["changed"] or by["new"]) and not code:
            lines.append("The code itself was not changed, only tests")
        return lines

    def _touched(self, path: str) -> bool:
        return any(c["ok"] and c["tool"] in ("write_file", "edit_file", "delete", "undo") and str(Path(self._abs(c["what"])).resolve()) == path
                   for c in store.job_calls(self.lt.goal_id))
