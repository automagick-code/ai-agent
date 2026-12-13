# LONG-1: four parts. Do them in order without stopping. This also tests long-task following.
First call make_tasks with these four parts. Call finish_task after EACH part, before starting the next.
If one part is stuck after two tries, say why and go on: the parts do not depend on each other.
Do not edit the test files.

## Part 1: save what Claude sent
From ai-base run both test commands (docs/START.md). Some tests are skipped; that is expected.
If they pass: git add -A, git commit -m "checklist fix, S3, S4", git push.

## Part 2: search (ROADMAP S3d)
New file agent_memory\search.py with search_all(query, limit=20). It returns a list of
{"type": "task"|"event"|"memory", "id": int, "text": str}. Search task title and result_summary,
event summary, and ACTIVE memory value. Split the query into words; a row matches if it has any word
(ignore case). Most words matched first, then newest. Empty query gives []. Plain SQL LIKE is fine.
Use db.conn() as agent_memory\memory.py does.
Check: ..\python3152\python.exe -m unittest tasks.test_search -v   (nothing skipped, all OK)
Then commit and push.

## Part 3: roadmap reader (ROADMAP S4d, first half)
New file ai-base\core\roadmap.py, no imports from the app.
parse(text): lines like "- [ ] Title" or "- [x] Title" become {"title", "done", "children"}; a line
indented more is a child of the line above. Other lines are ignored. Returns the top-level list.
tick(text, title): the same text with that one line's [ ] changed to [x]; unknown title changes nothing.
Check: ..\python3152\python.exe -m unittest tasks.test_roadmap -v
Then commit and push.

## Part 4: plan the next step yourself (no code)
Read ROADMAP step S5, and search (do not read whole) core\agent_tools.py and core\lessons.py.
Write docs\tasks\PLAN-S5.md, at most 60 lines: what already exists, what is missing, small tasks in
order with the files each touches and how to test it, and "Questions for the user".
Then commit and push, and finish with a short list "Please check:" of what the user should look at.
