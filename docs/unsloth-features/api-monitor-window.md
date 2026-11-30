# Feature 3 — API monitor window

Linked: [INDEX](../unsloth-features/INDEX.md)

> Replicate the entire Unsloth "API" window. Make it easily accessible by default
> from the main screen. Show exactly the prompt being fed. Copyable.

## Source
`studio/frontend/src/features/api-monitor/api-monitor-page.tsx` (1371 lines).

## Layout (from the component)
- **Header**: "API" title, server status badge (`Serving` / `Ready` / `No model loaded`),
  served model count.
- **Endpoint section**: Base URL with copy button, Reload, Eject / Eject all.
- **Served models table**: model name, Context (circle chip), Speed (tok/s), Total
  time avg, Requests (+ error count), action buttons (settings, reload, eject).
- **Traffic summary grid** (6 stats): In flight, Requests, Errors, Avg latency,
  Generation speed, Tokens (in/out).
- **Request log**: search box (matches model / endpoint / prompt / reply / error),
  status filters (All / In flight / Completed / Errors / Cancelled), model filter,
  pause/resume, refresh, clear.
- **Request row**: status dot, endpoint, prompt preview, reply preview, age.
- **Request detail**: selected request detail.
- **Saved model settings** panel + **API example** dialog.
- Copyable: individual fields + "copy the whole thing".

## Metrics (from `stats.ts` — `computeStats`)
| Stat | Meaning |
|------|---------|
| active | requests "in flight" (status `running`) |
| total | total requests |
| completed / errors / cancelled | by lifecycle status |
| avg/max latency | request runtime |
| total tokens | sum of all request tokens |
| input / output tokens | prompt vs generated |
| error rate | errors ÷ finished |
| tokens/sec | generated tokens over decode time |

## Context circle chip (from `ContextUsageChip`)
Shows used/total context as a **circle chip** with a percentage, color-coded:
- **red** if > 90% filled
- **amber** if > 75% filled
- **accent** otherwise

## Prompt preview (from `payload-preview.ts`)
- **12,000-char preview**, split head/tail with
  `[…] N characters omitted […]` (mirrors SGLang's request log so a head-only cut
  doesn't hide the turn being answered).
- **Full copy** available (up to 1,000,000 chars) even when preview is truncated.
- Surrogate-pair safe at the cut points.

## Make it accessible from the main screen
- Add the API window as a **default-visible panel** on the main screen (currently
  the main screen has chat + settings only).
- "Easily accessible" — it should show by default, not be buried in settings.

## Plan (research → build → verify)
1. **Research** — map the full `api-monitor-page.tsx` structure and its data types
   (`ApiMonitorEntry`, `ApiMonitorStats`).
2. **Data source** — define where metrics come from: server HTTP endpoints that
   return the request log + stats, OR poll. (Unsloth's backend provides these.)
3. **Build window** — replicate the layout, stats grid, served-models table, request
   log with search/filters, prompt preview, context chip, copy buttons.
4. **Main-screen integration** — make it a default-visible panel.
5. **Verify** — window renders, live metrics update, prompt preview truncates safely,
   copy works.

## Guardrails
- Do **not** launch model inference as a check unless the owner requests it.
- The server must expose the metrics (in-flight, errors, latency, tokens/sec,
  request log, prompts). If llama.cpp doesn't expose these yet, that's a server-side
  task to add first.
