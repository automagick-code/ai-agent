"""Runs a project's tests in its own Python and writes the result as JSON. Started by checks.py, alone:
python -I runtests.py job.json   (job: top, start, how, out)"""
import json
import sys
import unittest


def with_unittest(job):
    loader = unittest.TestLoader()
    package = job["package"]
    suite = loader.discover(job["start"], pattern="test*.py", top_level_dir=job["top"] if package else None)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=0).run(suite)
    failed = {}
    for test, text in result.failures + result.errors:
        failed[str(getattr(test, "id", lambda: test)())] = text[-2500:]
    for test in result.unexpectedSuccesses:
        failed[test.id()] = "was expected to fail, but passed"
    return {"ran": result.testsRun, "failed": failed}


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

    pytest.main(["-q", "-p", "no:cacheprovider", job["start"]], plugins=[Watch()])
    return {"ran": len(seen), "failed": failed}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        JOB = json.load(f)
    sys.argv = [sys.argv[0]]
    for place in (JOB["start"], JOB["top"]):        # the project's folder ends up first
        sys.path.insert(0, place)
    if JOB["how"] == "pytest":
        try:
            OUT = with_pytest(JOB)
        except ImportError:
            OUT = {"ran": 0, "failed": {}, "none": "pytest is not installed in this project's Python"}
    else:
        OUT = with_unittest(JOB)
    with open(JOB["out"], "w", encoding="utf-8") as f:
        json.dump(OUT, f)
