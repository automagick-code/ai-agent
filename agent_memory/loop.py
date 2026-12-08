"""Agent loop — rebuilds a small prompt every step instead of growing chat history."""
import json
import time
import urllib.request
import urllib.error
from agent_memory.tools import Ctx, dispatch, schemas as tool_schemas, is_enabled


SYSTEM_PROMPT = (
    "You are an autonomous agent. Use the provided tools to accomplish the user's request. "
    "Call save_progress after each milestone. Use memory_write for durable facts. "
    "Use note_failure when an attempt fails — if it says escalate, stop and report. "
    "Use task_complete when the active task is finished."
)


def _count_tokens(text: str) -> int:
    """Rough token count: ~4 chars per token."""
    return max(1, len(text) // 4)


def run_agent(ctx, user_request, model_call, run_tool=None, extra_tools=None,
              max_steps=50, mode="advanced"):
    """Run the agent loop. Returns {status, final, steps} or {status, escalate, ...}."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    last_tool_output = ""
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
            if last_tool_output:
                user_msg += "\n=== LAST RESULT ===\n" + last_tool_output[:1500]

            messages = [{"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg}]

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
        for tc in tool_calls:
            name = tc.get("function", {}).get("name", "")
            args_str = tc.get("function", {}).get("arguments", "{}")
            try:
                args = json.loads(args_str)
            except (json.JSONDecodeError, TypeError):
                args = {}

            # Log tool call event
            evt_mod.log_event("tool_call", json.dumps({"tool": name}), task_id=ctx.task_id)

            # Dispatch
            if is_enabled(name) or not is_enabled(name):
                result = dispatch(name, args, ctx)
            else:
                result = {"ok": False, "error": f"tool '{name}' is disabled"}

            # Check for escalation from note_failure
            if name == "note_failure" and result.get("result", {}).get("action") == "escalate":
                return {"status": "escalate", "attempts": result["result"].get("attempts", 0),
                        "steps": step}

            # Log tool result
            evt_mod.log_event("tool_result", json.dumps({"tool": name, "result": str(result)}),
                              task_id=ctx.task_id)

            last_tool_output = json.dumps(result)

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
