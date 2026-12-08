# STAGE 06 — End-to-end scenario test (no model)

Goal: prove the design works. This is the acceptance test for stages 01-05. Do not add features here;
only write the test. If it fails, fix the earlier modules.

## Create `tests/test_06_scenario.py` (use DBTestCase). Steps:
1. Project `ai-agent`; goal `Build a GGUF downloader`.
   Tasks: `Design CLI interface`, `Implement Hugging Face download`, `Validate GGUF files`,
   `Add resume support`. Under the last one, subtask `Fix resume bug`.
2. `set_active` on `Fix resume bug`. Write memories: preference (global) "run without asking",
   project_fact `project_root`, command `test_command` = `python -m unittest`.
3. Log 50 `command_run` events. Event i has content `"OUTPUT_MARKER_%d " % i + "x" * 2000`.
   Log 20 `file_read` events and 1 `error` event (a failed attempt).
4. At events 10, 30, and 50, call `build_context(..., budget_tokens=3000)` and check:
   - text contains `Build a GGUF downloader` and `Fix resume bug`
   - tokens < 3000 and `over_budget` is False
   - no string `OUTPUT_MARKER_` with a number older than the 6 newest appears
   - token count at event 50 is within 15% of the count at event 10 (context stays flat)
5. `continuation_write` (next_action "add Range header, run tests"); rebuild context and check it appears.
6. `memory_write` the same `test_command` with a new value → superseded; context shows only the new one.
7. `evict_transient(keep_last=5)`, then `complete_and_advance(subtask, "Added Range support; tests pass")`.
   Then `archive_task_events(subtask)`.
8. Check:
   - the returned next task is None (all tasks done) OR the next unfinished task; assert whichever is
     correct for the tree you built, and that the parent `Add resume support` is now done
   - breadcrumb of the parent works
   - the preference memory is still returned
   - the DB still contains all 71+ events (nothing deleted): `event_counts()["total"] >= 71`

## Done when
All tests pass. Add a short "scenario passed" note to BUILD_LOG.md. Next: `07_tools.md`.
