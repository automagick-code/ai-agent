# Changes
- Chat: dropdown on #modelPill lists every installed quant ("Model:Quant") with play/stop buttons and a gear icon that calls modelSettings.select(key) → showView("model-settings"). Running model has green outline; hover = lighter bg, never inverted. Click outside to close.
- Removed auto-navigate to Models page on idle startup; app always starts on Chat.
- CSS: .model-dd (rounded container), .model-dd-item (pill rows), .running (green outline).
- test_declutter fails due to missing `tools.declutter` module — known issue.

