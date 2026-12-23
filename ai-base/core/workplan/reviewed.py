"""The review step in the chat (core/pieces/review.py): the plan is shown, the user says yes, "steps", "no", or what is wrong. The app reads the answer itself; the model
is only asked to fill in the sentences. After the yes a single piece of work goes the well-tested way of a job, several go one after the other as pieces."""
from __future__ import annotations

import json
import re

from agent_memory import db

from ..loops import app as loops
from ..pieces import cards as piece_cards
from ..pieces import chain, compose, madlib, review, walk
from . import appjob, board, followup, jobs, planner, store

_STEPS = re.compile(r"^\W*(?:show (?:me )?)?(?:the |all |every )*(?:small |single )?steps?\W*$", re.I)
_DROP = re.compile(r"^\W*(?:no|nope|stop|cancel|never ?mind|forget it|leave it|drop it)\W*$", re.I)
_MORE = re.compile(r"\b(?:but|except|also|only|instead|not|without|change|first|and)\b", re.I)

_ASKS = re.compile(r"^\W*(?:who|what|whats|when|where|why|how|which|is|are|can|could|does|do|did|should|will|would|was|were)\b|\?\s*$", re.I)
_CHATTY = re.compile(r"\b(?:you|your|yourself|we|that|it|this)\b", re.I)


def a_question(message: str) -> bool:
    """A real question about the world, not talk with the model: it is looked up, not answered from memory (12-22: "why do cats knead blankets")."""
    text = " ".join(str(message or "").split())
    return len(text.split()) >= 4 and bool(_ASKS.search(text)) and not _CHATTY.search(text)


class Reviewed:
    ask_loop = None                                   # set by api_agent: (question, shape, system, think) for the loops
    ask_plan = None                                   # set by api_agent: thinks, with a limit
    _user_rules: list = []
    say_now = ""                                      # the app's own reply: shown instead of asking the model

    def _review_key(self) -> str:
        return f"review:{self.chat}"

    def _review(self, message: str) -> bool:
        """True = the app has answered, or planned (then the job is open). False = not its business: everything goes on as before."""
        how = str(self.opt("plan.review"))
        if not self.driver or not self.ask or how == "off" or not self.chat:
            return False
        kept = json.loads(db.get_setting(self._review_key()) or "null")
        if kept:
            return self._review_reply(message, kept, how)
        if (compose.maker(message) or compose.named(message, self.base) or jobs.classify(message) == "app" or followup.last(self.chat) and followup.refers(message)
                or not (planner.needed(message) or jobs.classify(message) or jobs.about_files(message) or compose.worth_asking(message) or a_question(message))):
            return False
        try:
            return self._propose({"job": message, "said": [message], "talk": [], "asked": 0}, how)
        except Exception as exc:                      # the app's usual way still makes a plan of its own; it is only not shown first
            self.extra += f"The app could not show the plan first ({exc}).\n"
            return False

    def _propose(self, kept: dict, how: str) -> bool:
        ask, way = self._patient(self.ask_plan or self.ask), walk.Walk(kept["job"])
        way.said, way.rules = list(kept["said"]), walk.wishes(kept["said"])
        shape = madlib.JUST_WORK if kept["asked"] >= 2 else None
        left = [(r["set"], madlib.say(r)) for r in kept.get("plan") or []]
        got = ask(madlib.question(walk.hide(kept["job"]), (), left, kept["talk"], rules=way.rules, cannot=review.limits()), shape or madlib.SHAPE, madlib.SYSTEM) or {}
        wrong = walk.empty([walk.tidy(r) for r in got.get("row") or []])
        if wrong:
            got = ask(madlib.question(walk.hide(kept["job"]), (), left, kept["talk"], rules=way.rules, wrong=wrong, cannot=review.limits()), shape or madlib.SHAPE, madlib.SYSTEM) or {}
        if got.get("now") == "only talk" and not kept.get("plan"):
            return False
        if got.get("now") == "ask the user" and not madlib.SECRET.search(got.get("question") or ""):
            self._keep({**kept, "asked": kept["asked"] + 1, "question": got["question"]})
            self.say_now = got["question"]
            return True
        notes = way.take(got)
        if not way.plan or walk.empty(way.plan):
            return False                              # nothing usable came out: the way before the review step
        kept = {**kept, "plan": way.plan, "rules": way.rules, "wants": got.get("wants") or "", "question": ""}
        if how == "big" and review.simple(way.plan) and len(kept["said"]) == 1:
            return self._lone_question(way)
        self._keep(kept)
        self.say_now = review.text(kept["wants"], way) + ("\n\n" + "\n".join(f"({n})" for n in notes) if notes else "")
        return True

    def _lone_question(self, way: walk.Walk) -> bool:
        """Only something to find out: the loop does all of it, and its text is the answer. False = the older way (it needs a place the loops do not know)."""
        row = review.one_job(way.plan)
        if not row or not loops.can(self, row.get("look_in")):
            return False
        self.say_now = loops.answer(self, row, way.rules)
        return True

    @staticmethod
    def _patient(ask):
        def twice(*a):
            try:
                return ask(*a)
            except Exception:                         # too long, or an answer that was cut off
                return ask(*a)
        return twice

    def _keep(self, kept: dict | None) -> None:
        db.set_setting(self._review_key(), json.dumps(kept, ensure_ascii=False) if kept else "")

    def _review_reply(self, message: str, kept: dict, how: str) -> bool:
        text = walk.hide(message.strip())
        if _DROP.match(text):
            self._keep(None)
            self.say_now = "Dropped. Nothing was done."
            return True
        if kept.get("plan") and not kept.get("question"):
            way = self._way(kept)
            if _STEPS.match(text):
                self.say_now = review.text(kept["wants"], way, small=True)
                return True
            if appjob.said_yes(text) and not (len(text.split()) > 3 and _MORE.search(text)):
                self._keep(None)
                return self._start(kept, way)
        asked = f"(you asked: {kept['question']}) " if kept.get("question") else "(about the plan you showed) "
        try:
            made = self._propose({**kept, "said": [*kept["said"], text], "talk": [*kept["talk"], asked + text][-8:]}, how)
        except Exception as exc:
            made, why = False, f" ({exc})"
        else:
            why = ""
        if not made:                                  # 12-22: the model went to work without a plan here, and said it had written a file that was not there
            self._keep(kept)
            self.say_now = (f"I could not change the plan just now{why}. Nothing was started. " + ("Say it again in other words, say **yes** to start it as it was shown, or **no** to drop it." if kept.get("plan")
                            else "Say it again in other words, or **no** to drop it."))
        return True

    def _way(self, kept: dict) -> walk.Walk:
        way = walk.Walk(kept["job"])
        way.said, way.rules, way.plan = list(kept["said"]), list(kept.get("rules") or []), list(kept["plan"])
        return way

    def _start(self, kept: dict, way: walk.Walk) -> bool:
        """The yes: the job opens with the user's own first message, and what he added."""
        now, later = review.parts(way.plan)
        if not now:
            self.say_now = "There is nothing in it that I can do yet. Tell me if you want it another way."
            return True
        added = [s for s in kept["said"][1:] if s != kept["job"]]
        self.message = kept["job"] + (f"\n(Later the user added: {'; '.join(added)})" if added else "")
        self._open()
        self._user_rules = way.rules
        if way.rules:
            self.extra += "The user's rules for the whole job: " + "; ".join(way.rules) + "\n"
        if later:
            self.extra += "Not part of this job, the app can not do it yet; say so at the end: " + "; ".join(madlib.say(r) for r in later) + "\n"
        if self._lone_question(way):                  # find out > output, and nothing else: the two loops do all of it
            return True
        lone = len(now) == 1 and now[0]["set"] in ("make", "find_out") and not way.risks(now[0])
        if lone and jobs.classify(self.message):
            self._plan(self.message, [])              # one piece of work the app knows: the way that is tested most
            if self.steps():
                return True
        every = piece_cards.all_cards(self.base)
        rows, bad = chain.check(review.chain(now, way), every)
        if bad or not self._piece_plan(self.message, rows, [], "the plan the user said yes to"):
            self.say_now = "I could not turn this plan into steps, so nothing was started: " + ("; ".join(bad) or "no steps came out") + ". Tell me in other words what you want."
            return True
        try:
            self._yes_gates()
        except Exception as exc:                      # without the gates a "no" would not hold: rather nothing at all
            for s in self.steps():
                if not s["done"]:
                    store.close(s, "Not started.", "", "dropped")
            self.say_now = f"The app could not set up the safety stops for this plan, so nothing was started ({exc})."
        return True

    def _yes_gates(self) -> None:
        """What stands behind a "may I" runs only after a real yes: kept by the app, not left to the model."""
        st, gate = self._dstate(), None
        st["guard"], st["rules_of_user"] = {}, list(self._user_rules)
        for s in self.steps():
            if s["kind"] == "ask":
                gate = s["id"] if re.search(r"\bMay I do this now\b|\bask whether to go on\b", s["title"]) else gate
            elif gate:
                st["guard"][str(s["id"])] = gate
        self._dsave(st)

    def _no_yes(self, now: dict | None, st: dict) -> bool:
        """True = the step in front was closed, because the user did not say yes to what it hangs on."""
        gate = (st.get("guard") or {}).get(str(now["id"])) if now else None
        ask = next((s for s in self.steps() if s["id"] == gate), None) if gate else None
        if not ask or "The user answered:" not in str(ask["answer"] or "") or self._worked(ask):
            return False
        self.close(now, "Not done: the user did not say yes.", "", "dropped", by_app=True)
        return True

    def reviewed(self, message: str) -> str | None:
        """For begin(): None = go on as before, else what to show about the plan ("" = nothing)."""
        if not self._review(message):
            return None
        return board.plan(self.steps(), self.now()) if self.mine and not self.say_now else ""
