import json
import tempfile
import unittest
from pathlib import Path

from core import approvals, context_budget, roles
from core.catalog import load


class Round5Tests(unittest.TestCase):
    def test_approval_timeout_is_not_a_denial(self):
        approvals.WAIT_SECONDS = 1
        steps = approvals.wait({"summary": "x"})
        next(steps)
        with self.assertRaises(StopIteration) as done:
            while True:
                next(steps)
        self.assertIsNone(done.exception.value)
        approvals.WAIT_SECONDS = 600

    def test_roles_and_notes(self):
        base = Path(tempfile.mkdtemp())
        self.assertIn("Do it all", roles.names(base))
        roles.save(base, "Mine", "hello")
        roles.reset_or_delete(base, "Mine")
        self.assertNotIn("Mine", roles.names(base))
        roles.save(base, "Plain chat", "changed")
        roles.reset_or_delete(base, "Plain chat")
        self.assertIn("helpful", roles.read(base, "Plain chat"))

    def test_plain_chat_drops_oldest_and_summary_is_used(self):
        chat = [{"role": "system", "content": "s"}]
        for n in range(30):
            chat += [{"role": "user", "content": f"q{n} " + "x" * 800}, {"role": "assistant", "content": "a" * 800}]
        chat.append({"role": "user", "content": "LAST"})
        out = context_budget.fit(chat, 6000, 0.7, summarize=lambda m: "SUMMARY")
        self.assertEqual(out[0]["content"], "s")
        self.assertIn("SUMMARY", out[1]["content"])
        self.assertEqual(out[-1]["content"], "LAST")
        self.assertNotIn("q0 ", json.dumps(out))

if __name__ == "__main__":
    unittest.main()
