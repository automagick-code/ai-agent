# Settings Layout

How the 232 settings are presented in the UI. See `plans/settings-ui-plan.md` for the full plan.

## Principles

- **Flat**, not nested. No `Advanced ·` collapse groups. ~15 categories, each with its flags.
- **One home per flag.** No flag appears in two places.
- **Descriptions expand, not collapse everything.** Each setting has a chevron for its full description; the list itself stays readable.
- **Availability via graying**, not text. If the model can't use a control, it's greyed and (on hover) explains why.

## Layout

```
┌────────────────────┬──────────────────────────────────────────────┐
│ Categories (left)  │ Settings (right, grouped by category)         │
│                    │                                                │
│ ▸ Model files      │ [Model path]              auto   ▾ description│
│ ▸ GPU & placement  │ [Layers on GPU]           auto   ▾ description│
│ ▸ Memory mgmt      │ [KV offload]              on     ▾ description│
│ ▸ Sampling         │ [Temperature]             0.80  ▾ description│
│ ...                │                                                │
│ ▾ Logging          │ (collapsed)                                  │
└────────────────────┴──────────────────────────────────────────────┘
```

- Each row: control + name + default value.
- Chevron below each row → expandable full non-technical description.
- Compile-time flags get a small ⚙ marker.
- Unavailable controls grey out; hover shows the reason.

## Data

Descriptions come from the structured source in `plans/settings-ui-plan.md` §4 (one JSON entry per flag), so they're editable without touching app code.
