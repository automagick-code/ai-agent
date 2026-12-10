# Model Settings — left list refactor (2026-12-09)

Replaced dropdown #msPick with left-side model list (#msList). New: static/js/model_list.js (24 lines, exports drawList). Selection on open: running quant → starred → newest last_loads → Default template. Star toggle via /api/star. All 97 tests pass; test_declutter error is pre-existing.
