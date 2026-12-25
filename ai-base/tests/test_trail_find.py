"""The app searches itself (core/trail_find.py): no model as long as a word of it stands somewhere."""
import tempfile
import unittest
from pathlib import Path

from core import trail, trail_find as tf

SHOP = '''"""Orders."""
from shop import money


def goods(order):
    return sum(x["price"] for x in order["things"])


# with the rebate
@money.round
def to_pay(order):
    total = goods(order)

    if total > 100:
        total -= total * 0.1
    return total


LIMIT = 80


class Box:
    def careful(self):
        return "careful"
'''
JS = "export function open(a) {\n  if (a) {\n    go();\n  } else {\n    stop();\n  }\n}\n\nconst last = 1;\n"


class Find(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "shop").mkdir()
        (self.root / "shop" / "orders.py").write_text(SHOP, encoding="utf-8")
        (self.root / "main.py").write_text("from shop import orders\nprint(orders.to_pay({}))\n", encoding="utf-8")
        (self.root / "page.js").write_text(JS, encoding="utf-8")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "x.js").write_text("function to_pay(){}", encoding="utf-8")

    def test_a_function_comes_whole(self):
        got = tf.find(self.root, "def to_pay")
        self.assertIn("shop/orders.py:\n9| # with the rebate\n10| @money.round\n11| def to_pay(order):", got)
        self.assertIn("16|     return total", got)
        self.assertNotIn("LIMIT", got)
        self.assertIn('stands also in: main.py (1)', got)
        self.assertNotIn("node_modules", got)

    def test_a_word_a_constant_two_at_once_and_js(self):
        self.assertIn('24|         return "careful"', tf.find(self.root, "careful"))
        self.assertIn("19| LIMIT = 80", tf.find(self.root, "LIMIT"))
        got = tf.find(self.root, "def goods|LIMIT")
        self.assertTrue("5| def goods" in got and "19| LIMIT" in got)
        self.assertIn("7| }", tf.find(self.root, "function open"))

    def test_a_file_name_and_a_wrong_place(self):
        self.assertIn("Files with that name: page.js", tf.find(self.root, "page.js"))
        self.assertIn("there is no lib", tf.find(self.root, "to_pay", "lib"))

    def test_a_model_is_only_asked_when_nothing_is_found(self):
        asked = []

        def ask(q, shape):
            asked.append(q)
            return {"file": "shop/orders.py", "first": 11, "last": 16, "why": "it takes ten percent off"}
        tf.find(self.root, "to_pay", ask=ask)
        self.assertEqual(asked, [])
        self.assertIn("probably it (it takes ten percent off)", tf.find(self.root, "where the discount is worked out", ask=ask))
        self.assertEqual(len(asked), 1)
        self.assertIn("was not found in 3 files", tf.find(self.root, "where the discount is worked out", ask=lambda q, s: {}))

    def test_what_led_it_astray(self):
        self.assertIn("orders.to_pay({})", tf.find(self.root, "orders\\.to_pay\\("))
        self.assertIn("was not found", tf.find(self.root, "def test_line", ask=lambda q, s: self.fail("a guess")))

    def test_one_file_without_a_model(self):
        def never(*a):
            raise AssertionError("a model was asked")
        t = trail.Trail(never)
        long = SHOP + "".join(f"\n\ndef other_{n}(a):\n    return a + {n}\n" for n in range(30))
        text = "\n".join(f"{n}| {x}" for n, x in enumerate(long.splitlines(), 1))
        got = t.focus(text, "def to_pay", "orders.py")
        self.assertIn("11| def to_pay", got)
        self.assertNotIn("other_3(a):\n", got.split("[what else")[0])
        self.assertEqual(t.focus(text, "all", "orders.py"), text)
        self.assertEqual(t.focus(text, "orders", "shop/orders.py"), text)      # only its own name: he wants the file


if __name__ == "__main__":
    unittest.main()
