"""For small_tests.py: unittest classes among the tests, and what is said about a test that did not pass. Runs in the project's Python (3.8 on), nothing but Python itself."""
import os
import re
import sys
import traceback
import unittest

from . import small_pytest as small


class Classes:
    """The other half of the runner: a unittest class runs as unittest runs it."""

    def unittest(self, key, cls, table, marks):
        names = [n for n in unittest.TestLoader().getTestCaseNames(cls) if not self.name or self.name in dotted("%s::%s" % (key, n))]
        if not names:
            return
        if any(isinstance(v, small.Fixture) for c in cls.__mro__ for v in vars(c).values()) or any(m.name == "usefixtures" for m in marks) or any(d.fix.autouse for n, ds in table.items() if not n.startswith(" ") for d in ds):
            for n in names:
                self.cannot["%s::%s" % (key, n)] = "a fixture around a unittest class " + small.ITSELF
            return
        suite, keys, result, needs = unittest.TestSuite(), {}, unittest.TestResult(), {}
        for n in names:
            self.last = "%s::%s" % (key, n)
            try:
                if self.look([*small.marks(getattr(cls, n)), *marks], vars(sys.modules[cls.__module__])):
                    raise small.Needs("mark.xfail on a unittest class")
            except BaseException as exc:
                self.count(self.last, exc)
                continue
            test = cls(n)
            keys[test.id()] = self.last
            suite.addTest(test)
        small.asked.clear()

        def after(test, stop=result.stopTest):
            if small.asked:
                needs[test.id()] = small.asked[0]
            small.asked.clear()
            stop(test)
        result.stopTest = after
        with self.caught():
            if " module" in table:
                try:
                    self.value(" module", {"given": {}, "table": table, "func": None, "cls": cls, "self": None})
                except BaseException as exc:
                    return self.count(key, exc)
            suite.run(result)
        wrong = {}
        for test, text in [*result.failures, *result.errors, *((t, "was expected to fail, but passed") for t in result.unexpectedSuccesses)]:
            id_ = getattr(test, "test_case", test).id()
            wrong.setdefault(id_ if id_ in keys else "", text)
        skipped = {getattr(t, "id", str)() for t, _why in result.skipped}
        if "" in wrong or any(s not in keys for s in skipped):      # setUpClass: the tests of the class did not run
            if "" not in wrong:
                self.skipped += len(keys)
                return
            wrong = dict.fromkeys(keys, wrong[""])
        for id_, mine in keys.items():
            if id_ in skipped:
                self.skipped += 1
            elif id_ in needs:
                self.cannot[mine] = needs[id_]
            elif id_ in wrong and (gone := missing(wrong[id_], self.top)):
                self.cannot[mine] = gone
            else:
                self.done[mine] = 1
                if id_ in wrong:
                    self.failed[mine] = wrong[id_][-2500:]


def trace(exc):
    tb, here = exc.__traceback__, os.path.dirname(os.path.abspath(__file__))
    while tb and os.path.dirname(os.path.abspath(tb.tb_frame.f_code.co_filename)) == here or tb and "importlib" in tb.tb_frame.f_code.co_filename:
        tb = tb.tb_next
    return "".join(traceback.format_exception(type(exc), exc, tb)).replace("_symphony.small_pytest.", "")


def missing(text, top):
    """"needs the package numpy" when a test ended because one is not installed; "" when it was something else, or a file of the project."""
    m = re.findall(r"^(?:E\s+)?ModuleNotFoundError: No module named '([\w.]+)'", text, re.M)
    name = m[-1].split(".")[0] if m else ""
    if name in ("pytest", "_pytest"):
        return small.ITSELF
    places = [top, *(p for p in sys.path if p)]
    if not name or any(os.path.exists(os.path.join(p, name)) or os.path.exists(os.path.join(p, name + ".py")) for p in places):
        return ""
    return "needs the package %s, which is not installed" % name


def dotted(key):
    file, _, name = key.partition("::")
    return file[:-3].replace("/", ".") + "." + re.sub(r"\[.*", "", name).replace("::", ".") if name else file


def printed(got, seconds):
    """Like unittest, so that whoever reads its answers can read this one too."""
    out = []
    for key, text in got["failed"].items():
        where, case = dotted(key), re.search(r"\[.*", key)
        out.append("%s\nFAIL: %s (%s)%s\n%s\n%s\n" % ("=" * 70, where.rpartition(".")[2], where, " " + case[0] if case else "", "-" * 70, text))
    left, whys = len(got["cannot"]), sorted(set(got["cannot"].values()))
    more = "%d could not run here: %s" % (left, "; ".join(whys[:4])) if left else ""
    if left and not got["ran"]:
        return "TESTS NOT RUN: %s" % more
    out.append("%s\nRan %d test%s in %.3fs\n" % ("-" * 70, got["ran"], "" if got["ran"] == 1 else "s", seconds))
    out.append("FAILED (failures=%d%s)" % (len(got["failed"]), "; " + more if more else "") if got["failed"] else "OK" + (" (%s)" % more if more else "") if got["ran"] else "NO TESTS RAN")
    return "\n".join(out)
