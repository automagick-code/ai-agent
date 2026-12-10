# Changes
- Chat composer restyled as one rounded box: textarea on top, round arrow send-btn at top-right inside box.
- Bottom row: left = `.chip` showing port + "· logs" (click → fetch /api/log in `<dialog>`); right = ctx placeholder + `#modelPill`.
- paintControls(s) drives port chip visibility (s.server.port), ctx info, and model pill text from state.
- test_declutter fails due to missing `declutter` import — known issue.

