# Step 3: API page
Add nav button data-view="api" "API" in sideSettings, section view-api, static/js/api_page.js (NOT api.js,
that name is taken), register in app.js. Read static/js/chat_settings.js for the shape.

1. Top: "Server address" with http://127.0.0.1:8137/v1 and a "Copy" button. Muted: "Works while the app is open
   and a model is loaded. Only programs on this computer can reach it."
2. Counters: total, in progress, errors, average tok/s.
3. Filter pills: All, In flight (running), Completed, Errors, Cancelled. A search box over the prompt.
4. Left list, one row each: endpoint, "N s ago", duration, tok/s, first 60 characters of the prompt.
   Right: the selected one: state, HTTP status, time, prompt and output tokens, stop reason, full prompt.
   Show prompts with textContent only, NEVER innerHTML.
5. Poll /api/requests every 2 seconds ONLY while this page is visible.
