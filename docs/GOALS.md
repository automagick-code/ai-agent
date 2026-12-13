# GOALS (from the user, 2026-12-13). Read before planning. Do not drop or shrink any point.

THE POINT OF THIS PROJECT: an agent with human-like working memory. Settings, model loading, UI and API
are only support for this. Without it, existing tools (Unsloth, Hermes) would be enough.
Full technical spec: memorymanagement.txt. Build on the agent_memory module (do not build a second system).

## End state
Give it almost any task. It works out that it must search the web, gathers the steps, makes a plan,
executes it until stuck, gets guidance, and carries on. Later it writes its own next prompts to the
planner model (Claude) itself.
The user hands it a new feature; it decides whether to code it itself or hand the user a prompt to
paste into the planner. As systems come online, move planning and prompting to the local model.

## Memory and prompt building
1. On every user message, first check memory for anything relevant. The program builds the prompt and
   spoon-feeds what is needed, when needed, as autonomously as possible.
2. Search existing memories by keywords and strings; hand candidates to the model to judge relevance.
3. Memory is a tree, stored in a defined JSON/database structure.
4. Categories decide when a memory is sent:
   user preferences: always. Tool knowledge: only with that tool. Project workflow: only in that project.
5. Store important information while working. Discard or close off the noise (e.g. a finished bug hunt)
   but keep the lesson: why a prompt failed, how to run a tool so it succeeds.
6. Keep the last few exchanges (about 5). Older material is turned into memories every turn as needed.
   Compression is never a separate step or the default; it is a last resort.
7. Know the size of the context window.
8. Keep it well organised. Stale things (an old tool tip once led the agent to try deleting
   agent_memory) must not steer it.
9. Importance marking: when it builds something big (a module), mark the folder important and tie it to
   the project. A later delete of it is refused with the reason, e.g. "important folder for later
   project implementation".

## Never lost, stuck or randomly stopping
10. Breadcrumbs: however deep the rabbit hole, it can always get back to the current task and goal.
11. Switch tasks and resume old ones later.
12. Given a roadmap, track and update it; see the big picture and the current step or problem.
13. Explicit rules for not getting lost, stuck or stopping early. Continue until done.
14. When stuck or needing an instruction, it knows what to do: take the user's instructions, or follow a
    workflow if one is given.
15. Blocked: try to fix it (perhaps search the web for that exact problem; advice online is mixed), record
    what was tried, undo it if it did not help. If still blocked, ask for help with a ready-made prompt.
    (Exact steps still to be decided with the user.)

## How we work
- The planner (Claude) owns the roadmap, remembers these goals, and tells the local agent how to code them.
- Give the local model everything it can do. Claude does small edits itself when that is cheaper and
  sends files (later, via the model).
- Revisions are expected. Ask the user if something is unclear or missing.
- Old features in other documents are still wanted, later. Memory is now.

## Also stated earlier (still true)
- The local model is a coordinator: asks clarifying questions, phrases the task for a stronger online
  model, gets instructions back, builds and tests. It reaches that model by API key, or by using
  programs as a user would.
- Human checkpoints are fine. Automate what the user does by hand today.
- Later: MCP, git, tool loader, browser-login authorization, download and configure a model from
  Unsloth's notes.
