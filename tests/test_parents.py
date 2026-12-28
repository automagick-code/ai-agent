"""The settings of the model a model is built on (core/modelparents.py, pagebook.py): found, carried over, and the own page wins. No internet: Hugging Face is a dict."""
import io
import json
import unittest
from unittest import mock

from core import hf, modelpage, modelpage_ask, modelparents, page_rest, pagebook
from tests.test_speed import SPECS

LINK = "https://huggingface.co/"


def book(pages, tags=None, repo="me/Own", **more):
    def readme(name):
        got = pages.get(name, "Hugging Face: HTTP 404")
        if got.startswith("Hugging Face:"):
            raise ValueError(got)
        return got

    def bases(name):
        if name in (tags or {}):
            return {"base": tags[name], "relation": ""}
        if name in pages and not pages[name].startswith("Hugging Face:"):
            return {"base": [], "relation": ""}
        raise ValueError("Hugging Face: HTTP 404")
    return pagebook.gather(repo, SPECS, None, readme=readme, tags=bases, **more)


def top(*base):
    return "---\nbase_model:\n" + "".join(f"- {b}\n" for b in base) + "---\n"


def offered(b):
    return {(c["page"], s["flag"]): s["value"] for c in b.configs for s in c["settings"] if not s["problem"]}


def names(b):
    return [p["repo"] for p in b.pages]


class Same(unittest.TestCase):
    """12-27 21:12: he looked at a packed file (GGUF), and the page of the original was treated as another model: most settings could not be ticked."""
    PAGES = {"me/Own-GGUF": "---\nbase_model: maker/A\n---\n# Files", "maker/A": "---\nbase_model: maker/B\n---\n```\nllama-server --temp 0.6 --ubatch-size 512\n```", "maker/B": "```\nllama-server --top-p 0.9 --ubatch-size 256\n```"}

    def test_the_original_of_a_packed_file_is_the_same_model(self):
        b = book(self.PAGES, repo="me/Own-GGUF")
        self.assertEqual({n: p["same"] for n, p in b.parents.items()}, {"maker/A": True, "maker/B": False})
        self.assertEqual(offered(b), {("maker/A", "--temp"): "0.6", ("maker/A", "--ubatch-size"): "512", ("maker/B", "--top-p"): "0.9"})
        self.assertIn("the original", b.configs[0]["source"])

    def test_everything_that_works_can_be_ticked(self):
        config = {"page": "maker/B", "label": "official", "settings": [{"flag": f, "value": v, "line": "x"} for f, v in (("--ubatch-size", "256"), ("--temp", "0.6"), ("--temp", "0.6"), ("--port", "80"), ("--nonsense", "1"), ("--threads", "eight"))]}
        got, have = page_rest.rows(config, set(), SPECS, [{"id": "temp", "flag": "--temp", "type": "float", "label": "Temperature"}], {}, lambda s: "because")
        self.assertEqual([(r["key"], r["value"], r["kind"], r["reason"]) for r in got], [("--ubatch-size", "256", "custom", "because"), ("temp", 0.6, "setting", "because")])
        self.assertEqual(have, {"--ubatch-size", "--temp"})


class Parents(unittest.TestCase):
    def test_the_parent_from_the_tags_of_a_model_without_a_description(self):
        b = book({"maker/A": "temperature=0.6, top_p=0.9"}, {"me/Own": ["maker/A"]})
        self.assertEqual(offered(b), {("maker/A", "--temp"): "0.6", ("maker/A", "--top-p"): "0.9"})
        self.assertEqual((b.configs[0]["parent"]["repo"], b.configs[0]["parent"]["sure"]), ("maker/A", True))
        self.assertIn("parent model", b.configs[0]["source"])
        self.assertEqual([m["repo"] for m in b.missed], ["me/Own"])

    def test_only_a_link_in_the_description(self):
        text = f"# Own\nTrained with [data]({LINK}datasets/x/y). GGUF: [here]({LINK}me/Own-GGUF)\n\nAn abliterated version of [Ornith 1.5]({LINK}maker/Ornith-1.5)."
        b = book({"me/Own": text, "maker/Ornith-1.5": "temperature=0.6, top_p=0.9"})
        self.assertEqual((names(b), b.parents["maker/Ornith-1.5"]["how"]), (["me/Own", "maker/Ornith-1.5"], "link"))
        self.assertEqual(modelparents.linked(f"See {LINK}maker/A for more.", "me/Own"), (["maker/A"], False))
        self.assertEqual(modelparents.linked(f"See {LINK}maker/A and {LINK}maker/B.", "me/Own"), ([], False))
        self.assertEqual(modelparents.linked(f"Based on the draft model {LINK}maker/D", "me/Own"), ([], False))
        self.assertEqual(modelparents.linked(f"## Merge of\n- {LINK}a/A\n- {LINK}b/B\n\nBye", "me/Own"), (["a/A", "b/B"], False))

    def test_a_chain_of_two_and_the_nearest_wins(self):
        b = book({"me/Own": top("mid/M") + "Use temperature=0.7, top_k=20", "mid/M": top("maker/A") + "Use temperature=0.9, min_p=0.05",
                  "maker/A": "Use temperature=1.0, min_p=0.1, top_p=0.95, top_k=20"})
        self.assertEqual(names(b), ["me/Own", "mid/M", "maker/A"])
        self.assertEqual(offered(b), {("me/Own", "--temp"): "0.7", ("me/Own", "--top-k"): "20", ("mid/M", "--min-p"): "0.05", ("maker/A", "--top-p"): "0.95"})
        last = {s["flag"]: s.get("beaten") for s in b.configs[-1]["settings"]}
        self.assertEqual((last["--temp"]["value"], last["--temp"]["own"], last["--min-p"]["page"], last["--top-k"]["same"], last["--top-p"]), ("0.7", True, "mid/M", True, None))
        self.assertEqual(len(modelpage.ideas(b.configs[-1])), 1)

    def test_what_belongs_to_the_file_of_the_parent_stays_there(self):
        b = book({"me/Own": top("maker/A"), "maker/A": "```\nllama-server -m a.gguf --temp 0.6 --jinja --ctx-size 32768 --gpu-layers 99 --spec-type draft-mtp --cache-type-k q8_0\n```\nNo separate draft model is needed."})
        self.assertEqual({f for _p, f in offered(b)}, {"--temp", "--jinja", "--ctx-size"})
        self.assertEqual(b.says, [])

    def test_a_loop_ends_and_a_chain_is_at_most_four_up(self):
        self.assertEqual(names(book({"me/Own": top("a/A") + "x", "a/A": top("me/Own") + "x"})), ["me/Own", "a/A"])
        many = {f"a/M{i}": top(f"a/M{i + 1}") + "x" for i in range(9)}
        self.assertEqual(names(book(many, repo="a/M0")), [f"a/M{i}" for i in range(5)])

    def test_a_missing_or_private_parent_is_said(self):
        b = book({"me/Own": top("gone/G", "shut/S") + "temperature=0.7", "shut/S": "Hugging Face: needs a login (gated model)"})
        self.assertEqual(names(b), ["me/Own"])
        self.assertEqual({m["repo"]: m["why"] for m in b.missed}, {"gone/G": "it is not there (anymore)", "shut/S": "it is private or needs a login"})

    def test_a_merge_has_several_and_none_is_certain(self):
        b = book({"me/Own": top("a/A", "b/B") + "x", "a/A": "temperature=0.6", "b/B": "temperature=1.0"})
        self.assertEqual(offered(b), {("a/A", "--temp"): "0.6", ("b/B", "--temp"): "1.0"})
        self.assertFalse(any(c["parent"]["sure"] for c in b.configs))

    def test_switched_off_and_the_raw_base_of_the_same_makers(self):
        self.assertEqual(names(book({"me/Own": top("a/A") + "x", "a/A": "y"}, parents=False)), ["me/Own"])
        self.assertEqual(names(book({"me/Own-9B": top("me/Own-9B-Base") + "x", "me/Own-9B-Base": "y"}, repo="me/Own-9B")), ["me/Own-9B"])

    def test_nothing_anywhere(self):
        b = book({})
        self.assertEqual((b.pages, b.configs, [m["url"] for m in b.missed]), ([], [], [hf.BASE + "/me/Own"]))

    def test_what_hugging_face_answers(self):
        def bases(data):
            with mock.patch.object(hf, "_open", return_value=io.BytesIO(json.dumps(data).encode())):
                return hf.bases("me/Own")
        self.assertEqual(bases({"tags": ["gguf", "base_model:x/y", "base_model:quantized:x/y"]}), {"base": ["x/y"], "relation": "quantized"})
        self.assertEqual(bases({"cardData": {"base_model": "x/y"}, "tags": []}), {"base": ["x/y"], "relation": ""})
        self.assertEqual(modelpage.front("---\nbase_model: [a/A, 'b/B']\n---\n")["base"], ["a/A", "b/B"])

    def test_the_loaded_model_may_join_a_parent_to_the_own_page(self):
        b = book({"me/Own": top("maker/A") + "temperature=0.7", "maker/A": "temperature=1.0, top_p=0.9"})
        got = modelpage_ask.check_answer('{"pick": [1, 2], "why": "x"}', b.configs)
        self.assertEqual((len(got["pick"]), got["dropped"]), (2, []))


if __name__ == "__main__":
    unittest.main()
