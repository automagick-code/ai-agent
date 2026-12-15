"""Context builder — assemble a small prompt from the database every turn."""
from agent_memory import tasks, memory, events, continuation


def estimate_tokens(text: str) -> int:
    """Estimate token count: len(text)//4 + 1."""
    return len(text) // 4 + 1


def build_context(project_id=None, goal_id=None, task_id=None, user_request="",
                  budget_tokens=3000, max_events=6) -> dict:
    """Build a context prompt from the database.

    Returns {"text": str, "tokens": int, "over_budget": bool, "sections": {name: tokens}}.
    """
    sections = {}

    # 1. GOAL PATH (breadcrumb) — always included
    breadcrumb_text = tasks.breadcrumb(task_id) if task_id else tasks.goal_line(goal_id)
    if breadcrumb_text:
        sections["GOAL PATH"] = f"=== GOAL PATH ===\n{breadcrumb_text}"

    # 2. ACTIVE TASK — always included
    active_task = tasks.get_task(task_id) if task_id else None
    if active_task:
        lines = [f"=== ACTIVE TASK ===", f"Title: {active_task['title']}"]
        if active_task.get("description"):
            lines.append(f"Description: {active_task['description']}")
        if active_task.get("acceptance_criteria"):
            lines.append(f"Acceptance criteria: {active_task['acceptance_criteria']}")
        attempts = active_task.get("attempts", 0)
        if attempts > 0:
            lines.append(f"Attempts so far: {attempts}")
        sections["ACTIVE TASK"] = "\n".join(lines)

    # 3. WHERE I LEFT OFF (continuation) — included if exists
    cont = continuation.continuation_latest(task_id, goal_id=goal_id)
    if cont:
        lines = ["=== WHERE I LEFT OFF ===", f"Objective: {cont['objective']}"]
        if cont.get("completed"):
            done_items = ", ".join(str(c) for c in cont["completed"])
            lines.append(f"Done: {done_items}")
        if cont.get("important_files"):
            files = ", ".join(str(f) for f in cont["important_files"])
            lines.append(f"Files: {files}")
        if cont.get("next_action"):
            lines.append(f"Next action: {cont['next_action']}")
        if cont.get("constraints"):
            constraints = "; ".join(str(c) for c in cont["constraints"])
            lines.append(f"Constraints: {constraints}")
        if cont.get("open_questions"):
            questions = "; ".join(str(q) for q in cont["open_questions"])
            lines.append(f"Open questions: {questions}")
        sections["WHERE I LEFT OFF"] = "\n".join(lines)

    # 4. KNOWN FACTS (memories) — included if any
    mem_items = memory.memory_for_context(
        project_id=project_id, goal_id=goal_id, task_id=task_id
    )
    if mem_items:
        lines = ["=== KNOWN FACTS ==="]
        for m in mem_items:
            scope_label = m.get("scope", "global")
            key = m.get("key", "")
            value = m.get("value", "")
            lines.append(f"- [{scope_label}] {key}: {value}")
        sections["KNOWN FACTS"] = "\n".join(lines)

    # 5. RECENT STEPS (events) — included if any, summaries capped at 80 chars
    evts_for_display = []
    if task_id:
        evts = events.recent_events(task_id, limit=max_events)
        if evts:
            for e in evts:
                summary = e.get("summary", "")
                evts_for_display.append((e["event_type"], summary[:80]))
            lines = ["=== RECENT STEPS ==="]
            for etype, summary in evts_for_display:
                lines.append(f"- {etype}: {summary}")
            sections["RECENT STEPS"] = "\n".join(lines)

    # 6. USER REQUEST — always included
    if user_request:
        sections["USER REQUEST"] = f"=== USER REQUEST ===\n{user_request}"

    # Assemble text and compute tokens
    parts = []
    section_tokens = {}
    for name, content in sections.items():
        parts.append(content)
        section_tokens[name] = estimate_tokens(content)

    full_text = "\n\n".join(parts)
    total_tokens = estimate_tokens(full_text)

    # Budget enforcement — shrink in order: drop RECENT STEPS → drop memories from end
    over_budget = False
    if total_tokens > budget_tokens:
        # 1. Drop RECENT STEPS entirely
        if "RECENT STEPS" in sections:
            del sections["RECENT STEPS"]
        parts = []
        for n, c in sections.items():
            parts.append(c)
        full_text = "\n\n".join(parts)
        total_tokens = estimate_tokens(full_text)

        # 2. Drop memories from the end (least specific first)
        while mem_items and total_tokens > budget_tokens:    # must end: the goal alone can be over budget
            mem_items_trimmed = mem_items[:-1]
            lines = ["=== KNOWN FACTS ==="]
            for m in mem_items_trimmed:
                scope_label = m.get("scope", "global")
                key = m.get("key", "")
                value = m.get("value", "")
                lines.append(f"- [{scope_label}] {key}: {value}")
            sections["KNOWN FACTS"] = "\n".join(lines)
            parts = []
            for n, c in sections.items():
                parts.append(c)
            full_text = "\n\n".join(parts)
            total_tokens = estimate_tokens(full_text)
            mem_items = mem_items_trimmed
            if not mem_items:
                del sections["KNOWN FACTS"]
                full_text = "\n\n".join(sections.values())
                total_tokens = estimate_tokens(full_text)

        if total_tokens > budget_tokens:
            over_budget = True

    return {
        "text": full_text,
        "tokens": total_tokens,
        "over_budget": over_budget,
        "sections": section_tokens,
    }
