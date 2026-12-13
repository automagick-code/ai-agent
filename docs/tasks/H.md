# Task H: remove the reply length limit
Read only: web\api.py (functions chat and the settings save), static\index.html (setMax),
static\js\settings.js, tests\test_http.py (around line 117).
Change:
1. web\api.py chat: max_tokens = None. Settings save: remove max_tokens.
2. index.html: delete the "Max response tokens" label. settings.js: delete the setMax uses.
3. tests\test_http.py: you MAY change the max_tokens lines, they test the removed setting.
Check: tests in START.md pass.
User checks: Settings has no "Max response tokens"; saving Settings still works; ask for a long
story: it finishes without stopping early.
