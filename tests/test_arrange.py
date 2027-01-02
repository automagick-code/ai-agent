"""12-27 11:52: he arranges pages and menu himself. The page part (static/js/arrange.js) is tried in a real browser; here: what is kept, and what is not taken."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from web import api


class Settings:
    def __init__(self):
        self.d = {}

    def update(self, **k):
        self.d.update(k)

    def load(self):
        return self.d


class Layout(unittest.TestCase):
    def test_it_is_kept_and_nothing_odd_comes_in(self):
        app = type("App", (), {"settings": Settings()})()
        good = {"pages": {"tools/rules": {"order": ["A"], "own": ["A"], "rows": {"A": ["Download files"]}}}, "menu": [{"name": "Mine", "own": True, "pages": ["Research"]}]}
        api.appearance(app, {"body": {"layout": {**good, "more": 1}}})
        self.assertEqual(app.settings.d["layout"], good)
        api.appearance(app, {"body": {"layout": {"pages": [], "menu": "x"}}})
        self.assertEqual(app.settings.d["layout"], {"pages": {}, "menu": []})
        api.appearance(app, {"body": {"layout": {"pages": {"x": "y" * 400_000}, "menu": []}}})
        self.assertEqual(app.settings.d["layout"]["pages"], {})


    def test_his_order_as_a_file(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(api.Path, "home", return_value=Path(tmp)):
            app = type("App", (), {"settings": Settings(), "base": Path(tmp)})()
            app.settings.d["layout"] = {"pages": {"look/": {"order": ["Fonts"]}}, "menu": []}
            path = api.order_file(app, {})["path"]
            self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")), app.settings.d["layout"])

    def test_new_names_reach_every_part(self):
        from core import options_fixed
        old, new = next(iter(options_fixed.RENAMED["look/"].items()))
        page = {"order": [], "own": [], "rows": {"A": ["|", old, "x"]}, "kids": {"x": old}, "folds": {old: False, "#A": True}, "names": {old: "mine"}, "joined": {"B": "A"}}
        got = options_fixed.layout({"pages": {"look/": page}})["pages"]["look/"]
        self.assertEqual((got["rows"], got["kids"], got["folds"], got["names"], got["joined"]), ({"A": ["|", new, "x"]}, {"x": new}, {new: False, "#A": True}, {new: "mine"}, {"B": "A"}))


@unittest.skipUnless(shutil.which("node"), "no node here")
class Order(unittest.TestCase):
    """static/js/arrange_order.js, without a page."""
    def run_js(self, body):
        file = (Path(__file__).resolve().parents[1] / "static/js/arrange_order.js").as_uri()
        js = f"import * as O from {json.dumps(file)}; const whole=(n)=>n===n.toUpperCase(), M=()=>[{{name:'one',groups:[['a','b','c'],['BOX'],['d']]}},{{name:'two',groups:[['e']]}}], out=[], see=(m)=>out.push(m.map(s=>s.groups)); {body}; console.log(JSON.stringify(out))"
        r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_up_down_inside_and_to(self):
        got = self.run_js("""let m=M(); O.step(m,'b',-1,{},whole); see(m); m=M(); O.step(m,'c',1,{},whole); see(m); m=M(); O.step(m,'d',1,{},whole); see(m);
            m=M(); O.step(m,'BOX',-1,{},whole); see(m); m=M(); O.step(m,'a',1,{b:'a'},whole); see(m); m=M(); O.under(m,'a','two',{b:'a'},whole); see(m);
            m=M(); O.beside(m,'e','b',true,{},whole); see(m); m=M(); O.beside(m,'BOX','b',false,{},whole); see(m); out.push(O.step(M(),'a',-1,{},whole), O.above(M(),'b',{},whole), O.above(M(),'a',{},whole))""")
        self.assertEqual(got, [[[["b", "a", "c"], ["BOX"], ["d"]], [["e"]]], [[["a", "b"], ["c"], ["BOX"], ["d"]], [["e"]]], [[["a", "b", "c"], ["BOX"]], [["d", "e"]]],
                               [[["BOX"], ["a", "b", "c"], ["d"]], [["e"]]], [[["c", "a", "b"], ["BOX"], ["d"]], [["e"]]], [[["c"], ["BOX"], ["d"]], [["e", "a", "b"]]],
                               [[["a", "b", "e", "c"], ["BOX"], ["d"]], []], [[["a"], ["BOX"], ["b", "c"], ["d"]], [["e"]]], False, "a", ""])

    def test_kept_and_read_again(self):
        got = self.run_js("""const p={order:['gone'],rows:{one:['|','a','z','b'],two:['|','e']}}; O.write(p,M()); out.push(p.order,p.rows.one,O.read(p.rows.one,[]),O.read(['c','a','x'],[['a','b'],['c']]),O.sorted(['n','a','b'],(x)=>x,['b','a']))""")
        self.assertEqual(got, [["one", "two", "gone"], ["|", "a", "z", "b", "c", "|", "BOX", "|", "d"], [["a", "z", "b", "c"], ["BOX"], ["d"]], [["a", "x"], ["c"]], ["n", "b", "a"]])


if __name__ == "__main__":
    unittest.main()
