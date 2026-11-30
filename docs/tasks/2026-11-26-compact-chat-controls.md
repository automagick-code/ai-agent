# Task: Compact chat controls and collapsible gateway details

- **Status:** IMPLEMENTED; owner visual verification pending.
- **Owner request:** Shrink reasoning effort to an icon that expands; make gateway details collapse when clicked again; integrate diagnostics into the gateway display with an interactive cursor; keep the model visible but compact.
- **Roadmap link:** Phase 0 chat usability.
- **Related task:** [`2026-11-26-chat-response-and-controls.md`](2026-11-26-chat-response-and-controls.md).

## Plan and progress

- [x] Replace the always-visible effort selector with a compact expandable sparkle control.
- [x] Keep the selected effort in the menu and expose it in the icon tooltip.
- [x] Turn gateway address/status into the health-check and details toggle.
- [x] Make repeated gateway clicks collapse the diagnostics panel.
- [x] Narrow the visible model picker while preserving its selected model text.
- [x] Update user and contributor documentation.
- [ ] Owner visually checks the composer, effort popup, gateway toggle open/close, and model name.

## Implementation notes

- Effort remains persisted in browser local storage and retains the existing request budgets.
- Opening gateway details calls the existing diagnostics endpoint; closing the panel does not issue another request.
- The model picker remains a native select for keyboard access and full model names in its options; CSS clips long names within the composer.
- Clicking outside the effort popup closes it.

## Verification

- Static review of the changed HTML, CSS, and JavaScript is complete.
- Automated tests and live model/UI checks have not been run for this visual refinement.
- Owner verification pending.

## Handoff

If the sparkle glyph is unclear in the owner's font/theme, replace it with a familiar sliders/tune icon while keeping the control keyboard accessible and retaining the current selected-effort tooltip.
