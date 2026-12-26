"""The look of the plan beside the chat (static/js/plan_go.js, plan_steps.js, plan_folds.js): green and red text, the reason in words, what is folded.
The page's own files run in Node when it is on this PC, with a small stand-in for the browser; without Node only the colors are looked at."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core import plan_walk, stack_view
from core.stack import DONE, Stack

STATIC = Path(__file__).parent.parent / "static"
NODE = shutil.which("node")

BROWSER = """
class El { constructor(tag) { this.tag = tag; this.nodeType = 1; this.kids = []; this.at = {}; this.on = {}; this.className = ""; }
  setAttribute(k, v) { this.at[k] = v; } addEventListener(k, f) { this.on[k] = f; } append(x) { this.kids.push(x); }
  get text() { return this.kids.map((k) => k.nodeType === 1 ? k.text : k.words).join(""); }
  find(c) { return this.className.split(" ").includes(c) ? this : this.kids.filter((k) => k.nodeType === 1).map((k) => k.find(c)).find(Boolean); } }
const store = {};
globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
globalThis.document = { querySelector: () => null, createElement: (t) => new El(t), createTextNode: (words) => ({ nodeType: 3, words }) };
const S = await import("./plan_steps.js"), G = await import("./plan_go.js"), F = await import("./plan_folds.js");
const hands = { chat: () => "c1", picked: () => null, again() {}, send() {} };
const rows = (plan, more = {}) => S.list(plan, { ...hands, ...more }).map((r) => r.find("plan-row") ? r.find("plan-what").text : r.text);
const row = (plan, words) => S.list(plan, hands).find((r) => r.find("plan-row") && r.find("plan-what").text === words);
"""


def item(id_, parent=None, stands="waiting", **more):
    return {"id": id_, "parent": parent, "number": str(id_), "level": 0 if parent is None else 1, "what": f"step {id_}", "text": f"step {id_}", "done_when": "", "stands": stands, "now": False, "path": False,
            "result": "", "pending": "", "hold": False, "kind": "", "small": False, **more}


def plan(*items, **more):
    return {"items": list(items), "open": True, "running": True, "held": False, **more}


class Colors(unittest.TestCase):
    def test_both_colors_can_be_read_on_every_ground_of_the_list(self):
        root = (STATIC / "style.css").read_text(encoding="utf-8").split("}")[0]
        color = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})", root))

        def light(hex_):
            parts = [int(hex_[n:n + 2], 16) / 255 for n in (1, 3, 5)]
            return sum(w * (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4) for w, c in zip((.2126, .7152, .0722), parts))
        for name in ("go", "no-go"):
            for ground in ("side", "panel", "panel2"):
                a, b = sorted((light(color[name]), light(color[ground])), reverse=True)
                self.assertGreater((a + .05) / (b + .05), 4.5, f"{name} on {ground}")


class Place(unittest.TestCase):
    def start(self):
        s = Stack()
        s.say("convert my songs")
        cards = [{"card": "run", "title": t, "blanks": {"what": t}, "done_when": "done"} for t in ("first", "second")]
        plan_walk.Walk(s, {"project": "p", "asked": [], "rules": [], "goals": [{"goal": "all", "covers": [], "cards": cards}]}, lambda *a: {"means": "", "wishes": [], "notes": [], "changes": []})
        return s

    def test_the_line_of_a_red_step_names_it_by_its_words(self):
        s = self.start()
        s.here["hold"] = True
        self.assertIn('waits for you before "', stack_view.view(s, 0)["where"])
        self.assertIn("first", stack_view.view(s, 0)["where"])

    def test_a_step_added_under_the_only_goal_is_done_last_and_not_swallowed(self):
        s = self.start()
        goal = next(r for r in stack_view.view(s, 0)["items"] if r["kind"] == "goal")
        stack_view.apply(s, [stack_view.fix(stack_view.view(s, 0), "add", goal["id"], "clean up")])
        s.tool("step_finished", {"step": "1.1", "result": "ok"})
        s.tool("step_finished", {"step": "1.2", "result": "ok"})
        self.assertEqual((s.here["what"], s.number(s.here)), ("clean up", "1.3"))
        s.tool("step_finished", {"step": "1.3", "result": "ok"})
        self.assertEqual(s.get(goal["id"])["state"], DONE)


@unittest.skipUnless(NODE, "Node is not on this PC")
class Look(unittest.TestCase):
    def js(self, code, **values):
        with tempfile.TemporaryDirectory() as tmp:
            for f in (STATIC / "js").glob("*.js"):
                shutil.copy(f, tmp)
            Path(tmp, "package.json").write_text('{"type": "module"}')
            Path(tmp, "try.js").write_text(BROWSER + "".join(f"const {k} = {json.dumps(v)};\n" for k, v in values.items()) + f"console.log(JSON.stringify({code}));", encoding="utf-8")
            got = subprocess.run([NODE, "try.js"], cwd=tmp, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def goes(self, p, id_):
        got = self.js("G.goes(p, p.items.find((i) => i.id === id))", p=p, id=id_)
        return got["go"], got["why"]

    def test_a_step_that_goes_is_green_and_a_stopped_one_is_red_without_a_light(self):
        p = plan(item(1), item(2, hold=True))
        got = self.js("[1, 2].map((n) => row(p, `step ${n}`)).map((r) => [r.className.split(' '), Boolean(r.find('plan-light')), r.find('plan-step').at.title])", p=p)
        self.assertIn("goes", got[0][0])
        self.assertIn("stops", got[1][0])
        self.assertEqual([got[0][1], got[1][1]], [False, False])
        self.assertIn("Green: it goes by itself", got[0][2])
        self.assertIn("Red: it will not begin before you say so", got[1][2])

    def test_a_step_under_a_red_one_is_red_too(self):
        go, why = self.goes(plan(item(1, hold=True), item(2, 1)), 2)
        self.assertIs(go, False)
        self.assertIn('belongs to "step 1"', why)

    def test_a_green_step_says_that_a_red_one_comes_first(self):
        go, why = self.goes(plan(item(1, hold=True), item(2)), 2)
        self.assertIs(go, True)
        self.assertIn('red step "step 1" comes first', why)

    def test_what_it_waits_for_stands_there(self):
        self.assertIn("until 18:00. Then it goes on by itself", self.goes(plan(item(1, hold=True, until={"says": "18:00"})), 1)[1])

    def test_nothing_goes_after_the_work_has_ended_but_what_he_adds_does(self):
        p = plan(item(1), open=False, running=False)
        self.assertIs(self.goes(p, 1)[0], False)
        self.assertIs(self.goes(plan(item(1, "x"), item("new-5"), open=False, running=False), "new-5")[0], True)

    def test_finished_steps_and_goals_have_no_color(self):
        p = plan(item(1, stands="done"), item(2, kind="goal"), item(3, 2))
        self.assertEqual([self.goes(p, n)[0] for n in (1, 2, 3)], [None, None, True])

    def test_the_place_of_the_work_keeps_its_sign(self):
        p = plan(item(1, stands="open", now=True))
        self.assertEqual(self.js("[row(p, 'step 1'), row({ ...p, held: true }, 'step 1')].map((r) => r.find('plan-mark').text)", p=p), ["\u25b6", "\u2016"])

    def test_one_click_on_the_sign_switches_and_the_text_opens_the_card(self):
        p = plan(item(1), item(2, hold=True))
        got = self.js("""(() => { const out = [], own = { ...hands, send: (x) => out.push(x), pick: (x) => out.push(x) }, all = S.list(p, own);
            for (const r of all.slice(0, 2)) { const s = r.find("plan-sign"); s.on.click(); out.push([s.tag, s.at.role, s.at["aria-checked"], s.at.title]); r.find("plan-step").on.click(); } return out; })()""", p=p)
        self.assertEqual(got, [{"do": "hold", "item": 1}, ["button", "switch", "true", "Click: red, the work stops before this step."], 1,
                               {"do": "free", "item": 2}, ["button", "switch", "false", "Click: green, it goes by itself."], 2])

    def test_what_has_begun_or_is_finished_has_a_sign_that_is_no_switch(self):
        p = plan(item(1, stands="done"), item(2, stands="open", now=True), item(3, stands="open", path=True), item(4, stands="not done"), item(5, stands="not needed"), item(6, small=True), item(7, kind="goal"), item(8))
        self.assertEqual(self.js("p.items.map((i) => { const r = row(p, i.what); return [Boolean(r.find('plan-sign')), Boolean(r.find('plan-mark'))]; })", p=p), [[False, True]] * 7 + [[True, True]])
        self.assertEqual(self.js("Boolean(row({ ...p, open: false }, 'step 8').find('plan-sign'))", p=p), False)

    def test_steps_under_a_step_are_open_also_when_it_is_finished(self):
        p = plan(item(1, stands="done"), *[item(n, 1, "done") for n in range(2, 9)], item(9), item(10, 9))
        self.assertEqual(self.js("rows(p)", p=p), [f"step {n}" for n in range(1, 11)])

    def test_what_he_folded_stays_folded_in_this_chat_only(self):
        p = plan(item(1, stands="open", path=True), item(2, 1, "open", now=True), item(3))
        got = self.js("(row(p, 'step 1').find('plan-fold').on.click(), [rows(p), rows(p, { chat: () => 'c2' }), JSON.parse(store['plan-folds']), row(p, 'step 1').find('plan-mark').text, (row(p, 'step 1').find('plan-fold').on.click(), rows(p))])", p=p)
        self.assertEqual(got, [["step 1", "step 3"], ["step 1", "step 2", "step 3"], {"c1": [1]}, "\u25b6", ["step 1", "step 2", "step 3"]])


if __name__ == "__main__":
    unittest.main()
