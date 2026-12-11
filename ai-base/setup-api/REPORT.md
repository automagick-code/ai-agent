# Report: API page setup

## Added
- `core/reqlog.py` — request logger (200-item in-memory ring buffer; begin/feed/end)
- `tests/test_reqlog.py` — reqlog unit tests
- `static/js/api_page.js` — API page module (counters, filter pills, search, list+detail, 2s polling)
- Nav button "API" in sideSettings

## Changed
- `core/webwrap.py` — imported reqlog; added begin(feed/end) calls in _forward and _relay
- `web/api_chat.py` — extracted `ensure_wrapper(app)` from llamachat; added GET /api/requests route
- `web/api.py` — chat() tries wrapper port first, falls back to st["port"]
- `tests/test_chat_api.py` — added test_requests_returns_list
- `static/index.html` — added view-api section and nav button
- `static/style.css` — added .api-counters, .api-layout, .api-list, .api-detail styles
- `static/js/app.js` — registered api_page module; added onHide cleanup for polling

## Test results
127 passed, 1 error (tests/test_declutter.py — allowed failure, missing tools.declutter module)

## Guessed
- Server address format: "http://127.0.0.1:8137/v1" (wrapper port + /v1 suffix)
- Polling uses api("/api/requests") directly; not through state() since it's a separate endpoint
