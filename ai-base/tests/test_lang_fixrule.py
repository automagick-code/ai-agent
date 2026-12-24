"""His rule: every loop has a FIX IT. A piece that works either leads to FIX IT (or to the older WAY OUT) itself, or says in its module FIXED_BY = "<piece>" who mends for it. A new piece without one fails here."""
import unittest

from core.lang import engine as e

NO_WORK = {"choose", "output", "later", "tell"}       # they ask, tell or write down; nothing in them can be repaired
MENDS = {"fix_it", "way_out"}
# what stood on 12-24 before the rule: who mends for it. Goes away when the module says it itself (FIXED_BY); nothing new belongs here
BEFORE = {"code": "code", "saved": "saved", "create_tool": "use_tool", "find_out": "use_tool", "look_into": "find_out", "get_done": "get_right", "get_right": "way_out"}
OWN = {"code", "saved"}                               # they change and test in a loop of their own ("left", "heal"), as he wanted it for code


def calls(module) -> set:
    return {s.piece.partition("@")[0] for s in module.table().steps.values() if s.piece}


def mended(name: str, seen=()) -> str:
    """"" when a way leads to a repair, else what is missing."""
    if name in MENDS or name in OWN:
        return ""
    if name in seen:
        return f"{' -> '.join(seen)} -> {name} goes round in a circle"
    module = e.load(f"{name}@{e.versions(name)[-1]}")
    if calls(module) & MENDS:
        return ""
    who = getattr(module, "FIXED_BY", None) or BEFORE.get(name)
    if not who:
        return f"{name}: nothing leads to fix_it, and it does not say FIXED_BY"
    if who not in e.every():
        return f"{name}: FIXED_BY names {who}, and there is no such piece"
    return mended(who, (*seen, name))


class TheRule(unittest.TestCase):
    def test_every_piece_that_works_can_be_mended(self):
        self.assertEqual([m for n in e.every() if n not in NO_WORK if (m := mended(n))], [])

    def test_a_new_one_without_is_found(self):
        import types
        from unittest import mock
        from core.loops.engine import END, Loop
        new = types.SimpleNamespace(table=lambda: Loop("new", "", "", "a", "a", 1, {"a": e.app("x", lambda s: ("ok", ""), {"ok": END}, 1, END)}))
        real = e.load
        with mock.patch.object(e, "versions", lambda n: ["v1"]), mock.patch.object(e, "load", lambda n, use=None: new if n.startswith("new") else real(n, use)):
            self.assertIn("does not say FIXED_BY", mended("new"))
            new.FIXED_BY = "nobody"
            self.assertIn("no such piece", mended("new"))
            new.FIXED_BY = "fix_it"
            self.assertEqual(mended("new"), "")


if __name__ == "__main__":
    unittest.main()
