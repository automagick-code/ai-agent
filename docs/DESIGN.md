# DESIGN (2026-12-13). The one design. Wins over memorymanagement.txt where they differ.

## What it must do (from the user)
- Point of memory: get a LONG task done on a small local model by helping it organize, focus and refocus.
  Every prompt is a new day; the prompt must carry what it needs to get back to where it was.
- Never worse than plain "keep everything until the context is full". (Up to ~100k is available.)
- The MODEL judges: what to keep, its category, keywords, which job it matters to, and how long.
  It must understand what it is doing and how it is expected to do it.
- Memories have IDs, so the model can update them. They carry up the task tree as far as the model says.
- The model must always KNOW when something was cut, and how to get it back. Never cut silently.
- No tight limits that make it fight the tool (no rejecting text for being too long).
- Errors: diagnose the cause (paths, env variables, shell syntax, search the web), fix, save the fix.
  No brute force. It changes how it uses a tool by remembering things about that tool.
- As little user interaction as possible. Forward progress over polish.

## Who does what
| App (ordinary code) | Model |
|---|---|
| Stores items and the task tree; gives IDs | Writes the items: text, type, keywords, how long |
| Decides WHEN to ask (forced moments below) | Decides WHAT to answer |
| Builds the prompt, shows breadcrumbs | Plans, splits tasks, does the work |
| Finds candidates by keywords, tool, project | Ignores the ones that do not apply |
| Detects failures and repeats | Diagnoses and fixes them |
| Says what was cut and how to reread it | Notes what it needs before it goes |

## The data item (existing `memories` table; add columns `keywords`, `tool`)
{"id": 12, "type": "note|fact|tool|lesson|preference|rule", "text": "...", "keywords": ["db","schema"],
 "keep": "task|parent|goal|project|always", "source": "agent_memory/db.py lines 40-60", "tool": ""}
- keep = how far up it travels: task (dies with it), parent, goal, project, always.
- Shown to the model as: `#12 [note, task 2.1] text (source)`.
- Changes: add, update #id, drop #id. Old versions are kept (status superseded/archived), never sent.

## The prompt, in this order (top stays the same, so llama-server reuses its cache)
1. Rules, and tools (each tool's description ends with its saved tool items).
2. Preferences, rules, project facts.
3. The conversation and tool results, UNCUT, until 70% of context.
4. Added to a copy of the newest message, never stored: goal > task > subtask (numbers), what is next,
   items for this branch, matching items.

## Forced moments (the app asks; answers use llama-server JSON-schema output, so format cannot be wrong)
- Task closes: "These are your notes for task N, and similar saved items. For each: drop, or keep how far?
  What would a later job need? At most 3 new, or none. Say if one replaces #id."
- About to cut (over 70%): "These results are about to leave. Note what you still need."
- Same tool fails twice: a subtask "fix: <tool>" is opened: "Find the CAUSE before retrying. Check the saved
  tool items, paths, env variables, shell syntax; search the web. Then save a tool item: what failed, why,
  the form that works." After 3 tried fixes: stop and ask for help with a filled-in prompt.

## Standing rules sent to the model
Work one subtask at a time; split big ones. After reading something you will need, save a note with the
exact names and line numbers before moving on. Do not reread what a note already answers. Finish the task,
then move to the next without asking.
