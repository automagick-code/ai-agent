# Task F: "Long task" box on the Chat screen, and it stays ticked
Read only: web\api_agent.py (options_post), static\index.html (the "promptStrip" line),
static\js\tools.js (the longBox lines), static\js\app.js (imports and the end).
Problem: options_post never saves long_task, and the box is in a bad place.
Change:
1. web\api_agent.py options_post: if "long_task" in body, app.settings.update(long_task=body["long_task"] is True).
2. index.html: inside promptStrip, after the Edit button:
   <label class="tool-row"><input type="checkbox" id="longTask"> Long task</label>
3. New file static\js\longbox.js: export init(). It reads api("/api/agent/options").long_task into the box,
   and on change posts api("/api/agent/options", {long_task: box.checked}). Import api from "./api.js".
4. app.js: import it and call its init(). tools.js: remove longBox and its label.
5. Add a test in tests\test_agent.py or test_http.py: posting long_task true makes GET return true.
User checks: box is next to Role on the Chat screen. Tick it, close and reopen the app: still ticked.
It is gone from the Tools screen.
