# Finish applying S1+S2
Read only: docs/START.md, docs/GOALS.md
1. Delete ai-base/static/js/longbox.js (no longer used).
2. In docs/START.md: replace the "Long task" checkbox line with "core\longtask.py + core\promptbuild.py:
   Advanced memory (switch on the Memory screen)". Add under "What we are building": "Read docs/GOALS.md."
3. Run both test commands. All must pass.
4. Commit everything with message "S1+S2 advanced memory" and push. Wait 10 seconds before checking.
5. Delete this task file.
User checks: Memory screen shows Advanced selectable; a multi-step job runs to the end by itself.
