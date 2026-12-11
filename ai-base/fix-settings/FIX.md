# Fix: settings page will not open

Work in ai-agent\ai-base. Do exactly what is listed. Do not retype or change the given files.

1. Copy, replacing the old files:
   - fix-settings/given/chat_settings.js -> static/js/chat_settings.js
   - fix-settings/given/llama_view.js    -> static/js/llama_view.js
   - fix-settings/given/tools.js         -> static/js/tools.js
2. Add this line at the very END of static/style.css:
   `#toolsList .check { display: block; margin: 6px 0; }`
3. Run `python -m unittest discover -s tests -t . -v`. Only the test_declutter error is allowed.
4. Do not start the app, do not use git. Say "Done".
