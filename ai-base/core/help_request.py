import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
def build(step, done, happened, tried, code, about_app=True):
    d = (ROOT / "docs" / "HELP.md").read_text(encoding="utf-8")
    t = d[d.index("You are advising"):].split("## When the answer comes back")[0]
    t = "\n".join(x.strip() for x in t.splitlines()).strip()
    if not about_app:       # 12-20: the template describes this app; for any other job those lines are wrong and confuse the helper
        t = re.sub(r"PROJECT:.*?(?=CURRENT STEP:)", "", t, flags=re.S)
        t = re.sub(r"REPLY RULES:.*", "REPLY RULES: Answer in short, plain steps. Say in one line what result means success.", t, flags=re.S)
    pairs = (("<id and title from ROADMAP.md>", step), ("<copy from the task file>", done),
             ("<what I did, exact error, what the user saw>", happened), ("<list>", tried),
             ("<file names and the few lines involved>", code))
    for old, new in pairs:
        t = t.replace(old, str(new))
    t = "\n".join(t.splitlines()[:60])
    p = ROOT / "help" / "request.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(t + "\n", encoding="utf-8")
    return t
