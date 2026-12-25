"""A story on paper with a pretend model: the app walks the plan, a failure goes to the planner, the plan ends."""
import json
import tempfile
import unittest
from pathlib import Path

from tasks import plan_cases as cases
from tasks import plan_story as story


class Story(unittest.TestCase):
    def test_it_walks_heals_and_ends(self):
        seen, java = [], {"here": False}

        def ask(port, talk, shape, think, stop):
            text = talk[1]["content"]
            if talk[0]["content"].startswith("You play the PC"):
                worked = "Java 25" in text.split("worked at now is")[1] or java["here"] or "2.1" not in text.split("worked at now is")[1][:6]
                java["here"] = java["here"] or "Java 25" in text.split("worked at now is")[1]
                return {"text": json.dumps({"worked": worked, "result": "fine" if worked else "Java runtime not found"}), "think": ""}
            happened = text.split("WHAT HAPPENED\n")[1]
            seen.append(happened)
            changes = [{"do": "add_before", "at": "2.1", "why": "java", "cards": [cases.card("get_ready", "Java 25", "there", what="java")]}] if "Java runtime" in happened else \
                [{"do": "fill" if "goal 4" in happened else "add_after", "at": "4", "why": "his program", "cards": [cases.card("use", "do it", "done", workflow="w", on="x")]}] if "The user says: \"great" in happened or "\"now C:" in happened or "\"and C:" in happened else []
            return {"text": json.dumps({"means": "x", "wishes": [], "notes": [], "changes": changes}), "think": ""}
        out = Path(tempfile.mkdtemp())
        story.play(1, "story_apart", out, lambda: False, {}, ask, lambda *a, **k: (cases.copy.deepcopy(cases.BASE), ""), "")
        said = (out / "summary.md").read_text()
        self.assertIn("everything is done", said)
        self.assertIn("- failed: 1\n", said)
        self.assertIn("- steps: 9\n", said)                          # 5 cards, java, one failed try more, three programs: 4 + 2 + 3
        self.assertTrue(any("mcp" in s for s in seen))


if __name__ == "__main__":
    unittest.main()
