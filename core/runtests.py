"""Runs a project's tests in its own Python and writes the result as JSON. Started by checks.py, alone:
python -I runtests.py job.json   (job: top, start, how, out)
{ran, failed: {test: text}} and, when there are some, cannot: {test: why it could not run}. Tests for pytest where pytest is not installed: small_tests.py."""
import importlib.util
import json
import os
import re
import sys
import types
import unittest


def with_unittest(job):
    loader = unittest.TestLoader()
    package = job["package"]
    suite = loader.discover(job["start"], pattern="test*.py", top_level_dir=job["top"] if package else None)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=0).run(suite)
    failed, cannot = {}, {}
    for test, text in result.failures + result.errors:
        name = str(getattr(test, "id", lambda: test)())
        why = small().say.missing(text, job["top"])
        if why:
            cannot[name.replace("unittest.loader._FailedTest.", "")] = why
        else:
            failed[name] = text[-2500:]
    for test in result.unexpectedSuccesses:
        failed[test.id()] = "was expected to fail, but passed"
    return {"ran": result.testsRun - len(cannot), "failed": failed, **({"cannot": cannot} if cannot else {})}


def small():
    """small_tests.py, which stands beside this file. The app's folder never comes onto the path of the tests: its names could stand in the way of theirs."""
    sys.modules.setdefault("_symphony", types.ModuleType("_symphony")).__path__ = [os.path.dirname(os.path.abspath(__file__))]
    return importlib.import_module("_symphony.small_tests")


def plugin(text, top):
    """Why a test could not run although pytest is here: a plugin or a package is missing. "" = it simply failed."""
    collect = small().collect
    m = re.search(r"fixture '(\w+)' not found", text)
    if m and m[1] in collect.PLUGIN:
        return "needs " + collect.PLUGIN[m[1]]
    if re.search(r"async def functions are not natively supported|requested an async fixture .* no plugin", text):
        return "an async test needs a plugin of pytest"
    return small().say.missing(text, top)


def with_pytest(job):
    import pytest
    seen, failed = set(), {}

    class Watch:
        def pytest_runtest_logreport(self, report):
            seen.add(report.nodeid)
            if report.failed:
                failed[report.nodeid] = str(report.longrepr)[-2500:]

        def pytest_collectreport(self, report):
            if report.failed:
                seen.add(report.nodeid)
                failed[report.nodeid or "collecting"] = str(report.longrepr)[-2500:]

    pytest.main(["-q", "-p", "no:cacheprovider", "--continue-on-collection-errors", job["start"]], plugins=[Watch()])
    cannot = {k: why for k, v in failed.items() if (why := plugin(v, job["top"]))}
    return {"ran": len(seen) - len(cannot), "failed": {k: v for k, v in failed.items() if k not in cannot}, **({"cannot": cannot} if cannot else {})}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        JOB = json.load(f)
    sys.argv = [sys.argv[0]]
    for place in (JOB["start"], JOB["top"]):        # the project's folder ends up first
        sys.path.insert(0, place)
    if JOB["how"] == "pytest":
        if importlib.util.find_spec("pytest"):
            OUT = with_pytest(JOB)
        else:
            OUT = small().Runner(JOB["top"], JOB["start"]).run()
    else:
        OUT = with_unittest(JOB)
    with open(JOB["out"], "w", encoding="utf-8") as f:
        json.dump(OUT, f)
