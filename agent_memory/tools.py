"""Tool layer — expose memory system as model-callable tools."""
import json
from dataclasses import dataclass, field
from agent_memory import db, tasks, memory, events, continuation


@dataclass
class Ctx:
    """Context for tool calls. task_id updated by tools that change active task."""
    project_id: int = None
    goal_id: int = None
    task_id: int = None


TOOLS = {
    "task_add": {"description": "Add a new task under the current goal or parent.",
                 "params": {
                     "title": {"type": "string", "required": True, "max_length": 120},
                     "description": {"type": "string", "required": False, "max_length": 500},
                     "parent_id": {"type": "integer", "required": False},
                 }},
    "task_set_active": {"description": "Set a task as active in the current goal.",
                        "params": {
                            "task_id": {"type": "integer", "required": True},
                        }},
    "task_complete": {"description": "Complete the current task and advance to next.",
                      "params": {
                          "result_summary": {"type": "string", "required": True, "max_length": 500},
                      }},
    "task_status": {"description": "Get breadcrumb, next task, and attempts for current context.",
                    "params": {}},
    "memory_write": {"description": "Write a durable memory entry.",
                     "params": {
                         "kind": {"type": "string", "required": True,
                                  "enum": ["preference", "project_fact", "command", "lesson"]},
                         "key": {"type": "string", "required": True, "max_length": 60},
                         "value": {"type": "string", "required": True, "max_length": 500},
                         "scope": {"type": "string", "required": True,
                                   "enum": ["global", "project", "goal", "task"]},
                     }},
    "memory_search": {"description": "Search durable memories by keyword.",
                      "params": {
                          "query": {"type": "string", "required": True, "max_length": 100},
                          "limit": {"type": "integer", "required": False, "max_length": 20},
                      }},
    "note_failure": {"description": "Log a failure and bump attempts counter.",
                     "params": {
                         "note": {"type": "string", "required": True, "max_length": 300},
                     }},
    "save_progress": {"description": "Save a continuation record with progress state.",
                      "params": {
                          "objective": {"type": "string", "required": True, "max_length": 200},
                          "completed": {"type": "array", "required": False},
                          "next_action": {"type": "string", "required": False, "max_length": 300},
                          "important_files": {"type": "array", "required": False},
                          "constraints": {"type": "array", "required": False},
                      }},
}

_ENABLED = {}


def set_tool_enabled(name: str, enabled: bool) -> None:
    """Enable or disable a tool by name."""
    _ENABLED[name] = enabled


def is_enabled(name: str) -> bool:
    """Check if a tool is enabled (default True)."""
    return _ENABLED.get(name, True)


def get_mode() -> str:
    """Get current operating mode."""
    return db.get_setting("mode", "advanced")


def set_mode(mode: str) -> None:
    """Set operating mode. Must be 'normal' or 'advanced'."""
    if mode not in ("normal", "advanced"):
        raise ValueError(f"Invalid mode '{mode}'; must be 'normal' or 'advanced'")
    db.set_setting("mode", mode)


def schemas() -> list:
    """Return OpenAI-style function schemas for enabled tools only."""
    result = []
    for name, spec in TOOLS.items():
        if not is_enabled(name):
            continue
        params = {}
        for pname, pinfo in spec["params"].items():
            entry = {"type": pinfo["type"]}
            if "max_length" in pinfo:
                entry["maxLength"] = pinfo["max_length"]
            if "enum" in pinfo:
                entry["enum"] = pinfo["enum"]
            params[pname] = entry
        required = [p for p, inf in spec["params"].items() if inf.get("required")]
        result.append({
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": {"type": "object", "properties": params, "required": required},
            },
        })
    return result


def tool_contract(name: str) -> str:
    """Return human-readable limits for a tool, e.g. 'title: maximum 120 characters'."""
    if name not in TOOLS:
        return f"Unknown tool '{name}'"
    lines = [f"Tool: {name}"]
    for pname, pinfo in TOOLS[name]["params"].items():
        parts = []
        if "max_length" in pinfo:
            parts.append(f"maximum {pinfo['max_length']} characters")
        if "enum" in pinfo:
            parts.append(f"one of {', '.join(pinfo['enum'])}")
        if parts:
            lines.append(f"{pname}: {'; '.join(parts)}")
    return "\n".join(lines)


def dispatch(name: str, args: dict, ctx: Ctx) -> dict:
    """Dispatch a tool call. Returns {ok, result} or {ok, error}. Never raises."""
    if name not in TOOLS:
        return {"ok": False, "error": f"unknown tool '{name}'"}
    if not is_enabled(name):
        return {"ok": False, "error": f"tool '{name}' is disabled"}

    # Validate required arguments
    for pname, pinfo in TOOLS[name]["params"].items():
        if pinfo.get("required") and pname not in args:
            return {"ok": False, "error": f"missing required argument '{pname}'"}

    # Validate unknown arguments
    valid_params = set(TOOLS[name]["params"].keys())
    for aname in args:
        if aname not in valid_params:
            return {"ok": False, "error": f"unknown argument '{aname}'"}

    # Type and length validation
    for pname, pinfo in TOOLS[name]["params"].items():
        if pname not in args:
            continue
        val = args[pname]
        if pinfo["type"] == "string" and not isinstance(val, str):
            return {"ok": False, "error": f"{pname} must be a string"}
        if "max_length" in pinfo and isinstance(val, str) and len(val) > pinfo["max_length"]:
            return {"ok": False,
                    "error": f"{pname} is {len(val)} characters; maximum is {pinfo['max_length']}."}

    # Enum validation
    for pname, pinfo in TOOLS[name]["params"].items():
        if pname not in args:
            continue
        val = args[pname]
        if "enum" in pinfo and val not in pinfo["enum"]:
            return {"ok": False,
                    "error": f"{pname} must be one of {', '.join(pinfo['enum'])}"}

    # Execute
    try:
        result = _execute(name, args, ctx)
        events.log_event("tool_result", json.dumps({"tool": name, "result": str(result)}),
                         task_id=ctx.task_id)
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _execute(name: str, args: dict, ctx: Ctx):
    """Execute a tool and return its result."""
    if name == "task_add":
        title = args["title"]
        desc = args.get("description", "")
        parent = args.get("parent_id")
        tid = tasks.add_task(ctx.goal_id, title, parent_id=parent, description=desc)
        return {"id": tid}

    elif name == "task_set_active":
        tasks.set_active(args["task_id"])
        ctx.task_id = args["task_id"]
        return {"status": "active"}

    elif name == "task_complete":
        result = tasks.complete_and_advance(ctx.task_id, args["result_summary"])
        if result:
            ctx.task_id = result["id"]
        return {"next_task": result}

    elif name == "task_status":
        breadcrumb = tasks.breadcrumb(ctx.task_id) if ctx.task_id else ""
        nxt = tasks.next_task(ctx.goal_id) if ctx.goal_id else None
        attempts = 0
        if ctx.task_id:
            t = tasks.get_task(ctx.task_id)
            if t:
                attempts = t.get("attempts", 0)
        return {"breadcrumb": breadcrumb, "next_task": nxt, "attempts": attempts}

    elif name == "memory_write":
        memory.memory_write(args["kind"], args["key"], args["value"],
                            scope=args["scope"],
                            project_id=ctx.project_id or None,
                            goal_id=ctx.goal_id or None,
                            task_id=ctx.task_id or None)
        return {"status": "written"}

    elif name == "memory_search":
        limit = args.get("limit", 10)
        results = memory.memory_search(args["query"], project_id=ctx.project_id, goal_id=ctx.goal_id,
                                       task_id=ctx.task_id, limit=limit)
        return {"results": results}

    elif name == "note_failure":
        if ctx.task_id:
            events.log_event("error", args["note"], task_id=ctx.task_id)
            attempts = tasks.bump_attempts(ctx.task_id)
            max_att = int(db.get_setting("max_attempts", "3"))
            action = "escalate" if attempts >= max_att else "retry"
        else:
            attempts = 0
            action = "escalate"
        return {"attempts": attempts, "action": action}

    elif name == "save_progress":
        continuation.continuation_write(
            ctx.task_id, goal_id=ctx.goal_id,
            objective=args["objective"],
            completed=args.get("completed", []),
            next_action=args.get("next_action"),
            important_files=args.get("important_files", []),
            constraints=args.get("constraints", []),
        )
        return {"status": "saved"}
