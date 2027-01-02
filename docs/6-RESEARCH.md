# 6. Research and the web
## Searching (`core/search_chain.py`)
Own keys first (Tavily, Brave), then free services in turn, then the result pages of search engines, last a hidden browser. A source that fails rests for a while. The same search within a day comes from the app's own store. The app waits between searches, as a person would.
Only public addresses can be reached (`webguard.py`). The hidden browser is empty: it has none of his logins. The list of websites of the agent's own browser (5-COMPUTER) does not count here: reading and searching stay free. Forms and logins go there.

## Research
Started by the word "research" in a message, by a step that says so, or by the form on Tools > Research (about, project, what he wants at the end).
1. Three to seven questions into a notes file.
2. Several searches, about 10 pages (setting, or "read 25 pages" in the message), at most 60 minutes. Makers' pages and source code first.
3. After each page the facts, names, versions and addresses go into the notes file, so a cleared chat loses nothing.
4. Pages that disagree: both are written down, and which is newer.
5. At the end one report: the answer first, then why, what was left out, what is not certain, all addresses.
The files stand in `research/` of the project. The rules can be edited in the settings (`web.research`).

## Results 12-25
| Research | Time | Judged |
|---|---|---|
| Coding agents, what helps | 11 min, 14 pages | good |
| Ghidra from the command line | 24 min, 79 calls | facts right against our own reference; wrote three reports instead of one (mended, not yet tried again) |

## Later: deep research
A working plan "research deeply" (see 8): a list of questions that grows, several sources for each fact, looking for gaps and contradictions until nothing new comes, one report with a table of claims and sources. The bar: more than a quick answer of a search AI, with details from source code and documentation. Test: "research Aider"; it must find the edit formats for each model and why, lazy coding, how the map grows without files in the chat, and the split into architect and editor.

## Jobs that come back are no research (0.61.1, his words 01-01 16:15)
His deal tracker was sent for "about 10 pages" at every step: `stack_kinds.is_research` fired on the word in a file path (`research/deals.md`) and on the planner's "Research: ". Now names of files do not count, and `known_way` (a timed job whose text does not say "do research", or a job that follows a flow) gets neither the research instructions nor the count of pages nor its time limit. Where the time of a run went: `job_runs.spent` (each tool step carries `took`), shown at the card of the run.
