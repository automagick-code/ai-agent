import json, sys, tempfile
from pathlib import Path
from unittest import mock

BASE = r"C:\Users\Ghost\ai-agent\ai-base"
AM = r"C:\Users\Ghost\ai-agent"
sys.path.insert(0, BASE)
sys.path.insert(0, AM)

from core import agent_loop, goals, longmode


def run_job(request, replies, **extra):
    base = Path(tempfile.mkdtemp())
    job = goals.open_for(base, "c")
    job.request = request
    job.start(request)

    def execute(name, args):
        if args.get("path") == "bad":
            raise ValueError("no such file")
        return "x" * 3000

    specs, run, fit = longmode.wrap(job, [], execute, lambda m, s: m)
    sent = []

    def fake(port, body, calls):
        sent.append(body["messages"])
        turn = replies(len(sent))
        if turn:
            calls[0] = {"id": str(len(sent)), "name": turn[0], "arguments": json.dumps(turn[1])}
        else:
            yield {"type": "content", "text": "ok"}

    with mock.patch.object(agent_loop, "_turn", fake):
        list(agent_loop.run(1, [{"role": "system", "content": "rules"},
                                {"role": "user", "content": request}],
                            specs, run, fit=fit, unfinished=job.unfinished, rebuild=True, **extra))
    return job, sent


script = [("make_tasks", {"tasks": ["one", "two"]})]
script += [("read_file", {"path": f"a{i}"}) for i in range(30)]
script += [("finish_task", {"finding": "read them"}), None, ("finish_task", {"finding": "did two"}), None]
job, sent = run_job("do one then two", lambda n: script[n - 1], must_finish=True)

worst = max((len(json.dumps(m)) for m in sent), default=0)
wi = sent.index(max(sent, key=len), 0) if sent else -1
print("prompts:", len(sent), "largest msg:", worst, "index:", wi)
for i, m in enumerate(sent):
    for part in m:
        c = part.get("content", "")
        if len(c) > 6000:
            print(f"  prompt {i} part {part.get('role')} len={len(c)} head={c[:120]!r}")
