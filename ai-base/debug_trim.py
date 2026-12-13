import sys, tempfile
sys.path.insert(0, r"C:\Users\Ghost\ai-agent")
from pathlib import Path
from core.longtask import LongTask

def step(name, n):
    return [{"role": "assistant", "content": "", "tool_calls": [
                {"id": str(n), "type": "function", "function": {"name": name, "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": str(n), "content": f"result {n}"}]

t = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
t.plan(["find it", "fix it"])
messages = [{"role": "system", "content": "rules"}, {"role": "user", "content": "Fix the bug please"}] + step("read_file", 1)
t.finish("bug is in a.py")
messages += step("finish_task", 2) + step("read_file", 3)

print("INPUT messages:", len(messages))
for i, m in enumerate(messages):
    if 'tool_calls' in m:
        print(f"  {i}: assistant {m['tool_calls'][0]['function']['name']}")
    else:
        print(f"  {i}: {m['role']} {m.get('content','')[:30]}")

out = t.trim(messages)
print("\nOUTPUT:", len(out))
for i, m in enumerate(out):
    if 'tool_calls' in m:
        print(f"  {i}: assistant {m['tool_calls'][0]['function']['name']}")
    else:
        print(f"  {i}: {m['role']} {m.get('content','')[:50]}")
