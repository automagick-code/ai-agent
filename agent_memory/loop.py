"""Agent loop — rebuilds a small prompt every step instead of growing chat history."""
import json
import time
import urllib.request
import urllib.error
from agent_memory.tools import TOOLS, Ctx, dispatch, schemas as tool_schemas


SYSTEM_PROMPT = (
    "You are an autonomous agent. Use the provided tools to accomplish the user's request. "
    "Call save_progress after each milestone. Use memory_write for durable facts. "
    "Use note_failure when an attempt fails — if it says escalate, stop and report. "
    "Use task_complete when the active task is finished."
)


def _count_tokens(text: str) -> int:
    """Rough token count: ~4 chars per token."""
    return max(1, len(text) // 4)


KEEP_STEPS = 4          # recent tool steps the model still sees
NEW_CHARS = 8000        # how much of the newest result it sees
OLD_CHARS = 600         # and of the earlier ones


def _recent(steps: list) -> list:
    """The last few tool steps as chat messages, so a result is not lost the moment it arrives."""
    out = []
    for number, (asked, results) in enumerate(steps[-KEEP_STEPS:], 1):
        limit = NEW_CHARS if number == len(steps[-KEEP_STEPS:]) else OLD_CHARS
        out.append(asked)
        out += [{"role": "tool", "tool_call_id": i, "content": text[:limit]} for i, text in results]
    return out


def run_agent(ctx, user_request, model_call, run_tool=None, extra_tools=None,
              max_steps=50, mode="advanced"):
    """Run the agent loop. Returns {status, final, steps} or {status, escalate, ...}."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    last_tool_output = ""
    steps = []
    step = 0

    while step < max_steps:
        step += 1

        # Build user message based on mode
        if mode == "advanced":
            from agent_memory import context as ctx_mod
            ctx_text = ctx_mod.build_context(
                project_id=ctx.project_id, goal_id=ctx.goal_id, task_id=ctx.task_id
            )["text"]
            user_msg = ctx_text + "\n=== USER REQUEST ===\n" + user_request
            messages = [{"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg}] + _recent(steps)

            offered_tools = list(tool_schemas())
            if extra_tools:
                offered_tools.extend(extra_tools)
        else:
            # Normal mode: growing history with trimming
            messages.append({"role": "user", "content": user_request})
            if len(messages) > 20:
                # Drop oldest after the first two (system + first user)
                messages = messages[:2] + messages[-18:]
            offered_tools = list(extra_tools) if extra_tools else []

        # Call model
        response = model_call(messages, tools=offered_tools if offered_tools else None)

        # Log model response
        from agent_memory import events as evt_mod
        content = response.get("content", "") or ""
        evt_mod.log_event("model_response", content[:200], task_id=ctx.task_id)

        # Check for tool calls
        tool_calls = response.get("tool_calls", [])
        if not tool_calls:
            return {"status": "done", "final": content, "steps": step}

        # Process tool calls
        calls = [{"id": tc.get("id") or f"call_{step}_{i}", "type": "function",
                  "function": tc.get("function", {})} for i, tc in enumerate(tool_calls)]
        asked = {"role": "assistant", "content": content, "tool_calls": calls}
        results = []
        for tc in calls:
            name = tc["function"].get("name", "")
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except (json.JSONDecodeError, TypeError):
                args = {}

            evt_mod.log_event("tool_call", json.dumps({"tool": name}), task_id=ctx.task_id)

            if name in TOOLS or run_tool is None:
                result = dispatch(name, args, ctx)          # memory tools (dispatch logs the result)
            else:
                try:                                        # files, web: supplied by the app
                    result = {"ok": True, "result": run_tool(name, args)}
                except Exception as e:
                    result = {"ok": False, "error": str(e)}
                evt_mod.log_event("tool_result", json.dumps({"tool": name, "result": str(result)}),
                                  task_id=ctx.task_id)

            if name == "note_failure" and result.get("result", {}).get("action") == "escalate":
                return {"status": "escalate", "attempts": result["result"].get("attempts", 0),
                        "steps": step}

            last_tool_output = result["result"] if isinstance(result.get("result"), str) else json.dumps(result)
            results.append((tc["id"], last_tool_output))
        steps.append((asked, results))
        if mode != "advanced":
            messages.append(asked)
            messages += [{"role": "tool", "tool_call_id": i, "content": text[:NEW_CHARS]} for i, text in results]

    return {"status": "max_steps", "steps": step, "final": last_tool_output[:1500]}


def http_model_call(base_url, api_key=None, model="local", timeout=300):
    """Return a callable that POSTs to an OpenAI-compatible endpoint."""

    def _call(messages, tools=None):
        body = {
            "model": model,
            "messages": messages,
        }
        if tools:
            body["tools"] = tools

        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(
            f"{base_url}/v1/chat/completions",
            data=data,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"HTTP {e.code}: {body_text}") from e
        except Exception as e:
            raise RuntimeError(str(e)) from e

    return _call
