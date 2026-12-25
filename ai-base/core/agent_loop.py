"""Talks to llama-server with tools: model asks for a tool, we run it, repeat until it answers."""
from __future__ import annotations

import contextlib
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Iterator

from . import approvals, errors, help_request, lastsent, live, textcalls, usage
from .policy import NotRun

MAX_REPEATS = 3     # the same failing call or error this many times = stuck
MAX_SAME = 5        # the same call giving the same answer this many times = going in circles
MAX_NUDGES = 3      # reminders in a row with nothing new done
MAX_TOTAL_NUDGES = 12
CHANGES = {"write_file", "edit_file", "delete", "change_where"}
MAX_TEXT_CALLS = 3  # tool calls written as text: told so at most this many times in a row
MAX_SAME_REMINDER = 2   # the same list of open tasks is pointed out at most twice


def _turn(port: int, body: dict, calls: dict) -> Iterator[dict[str, Any]]:
    """One model reply. Yields text events and collects tool requests into *calls*."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    heard, started = False, time.monotonic()
    said = started
    try:
        with contextlib.closing(live.lines(req)) as response:
            for raw in response:
                if raw is None:                 # a silent second
                    yield live.status("Waiting for the model" if heard else "The model is reading the prompt",
                                      time.monotonic() - started)
                    continue
                heard = True
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                    continue
                try:
                    data = json.loads(line[5:])
                except ValueError:
                    continue
                if data.get("error"):
                    raise ValueError(f"llama-server: {data['error']}")
                filled = usage.event(data)
                if filled:
                    yield filled
                delta = (data.get("choices") or [{}])[0].get("delta") or {}
                if delta.get("reasoning_content"):
                    yield {"type": "reasoning", "text": delta["reasoning_content"]}
                if delta.get("content"):
                    yield {"type": "content", "text": delta["content"]}
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(part.get("index", 0), {"id": "", "name": "", "arguments": ""})
                    function = part.get("function") or {}
                    call["id"] = part.get("id") or call["id"]
                    call["name"] += function.get("name") or ""
                    call["arguments"] += function.get("arguments") or ""
                    if time.monotonic() - said >= 0.5:
                        said = time.monotonic()
                        yield live.status(f"Writing a {call['name'] or 'tool'} request "
                                          f"({len(call['arguments'])} characters)", said - started)
                # yield finish reason when the model stops generating
                choice = (data.get("choices") or [{}])[0]
                if choice.get("finish_reason"):
                    yield {"type": "finish", "reason": choice["finish_reason"]}
    except urllib.error.HTTPError as exc:
        if body.pop("tool_choice", None) and not calls:      # this server cannot force a tool: ask without
            yield from _turn(port, body, calls)
            return
        raise ValueError(f"llama-server returned HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[-600:]}") from exc
    except OSError as exc:
        raise ValueError(f"Could not reach the model server: {exc}") from exc


def _bare(arguments: str) -> str:
    """The same call with another goal is still the same call."""
    try:
        args = json.loads(arguments or "{}")
        return json.dumps({k: v for k, v in args.items() if k != "goal"}, sort_keys=True) if isinstance(args, dict) and "goal" in args else arguments
    except ValueError:
        return arguments


def stuck(messages: list, call: dict, error: str) -> str:
    """The help request shown when the same call keeps failing."""
    goal = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"
                 and not str(m.get("content", "")).startswith(("[check]", "[app note]"))), "")
    text = help_request.build(goal.split("__NOTE__")[0].strip()[:300], "that step works", error[:600],
                              f"{call['name']} {call['arguments'][:300]} (kept failing)", "none",
                              about_app=bool(re.search(r"ai-agent|ai-base|this app", goal, re.I)))
    return ("I am stuck: the same step kept failing. Press Copy and paste this to a helper AI.\n\n"
            "```text\n" + text + "\n```")


def refused(question: dict, answer: bool | None) -> str:
    """What the model is told when the user did not say yes."""
    reason = "The user did not answer in time" if answer is None else "The user denied this"
    if answer is None and question.get("hold"):
        return (f"NOT RUN: {reason}. It is on their list now (number {question['hold']()}). This is not an error. Do not wait and do "
                "not try another way: go on with everything that does not depend on it, and mention it in your report.")
    return f"NOT RUN: {reason}. This is not an error and not a bug. Do not retry or try another way; ask the user what to do."


def _facts(fit) -> str:
    """Plan mode: what is open and what the app knows, when the loop ends the reply itself."""
    try:
        return fit.stopped() if getattr(fit, "stopped", None) else ""
    except Exception:
        return ""


def run(port: int, messages: list, specs: list, execute: Callable[[str, dict], str],
        max_tokens: int | None = None, gate: Callable | None = None, ctx: int | None = None,
        fit: Callable | None = None, unfinished: Callable[[], str] | None = None,
        rebuild: bool = False, must_finish: bool = False,
        open_fix: Callable[[str], None] | None = None, inbox=None, keep: bool = False, quiet: bool = False,
        checks=None, desk=None) -> Iterator[dict[str, Any]]:
    """rebuild: fit writes a new prompt each call, so the full history is kept here.
    must_finish: the user asked for the job, so a reply without tools does not end it.
    keep: work on the caller's list itself, so it holds the whole history afterwards (see transcript.py).
    checks: looks after changed files and runs the project's tests (see checks.py).
    desk: labels every answer and learns from what went wrong (see runner.py)."""
    messages = messages if keep else list(messages)
    failures: dict[str, int] = {}
    worked, nudges, total = False, 0, 0
    seen: set[str] = set()
    told, told_times = "", 0
    same: dict[tuple, int] = {}
    watch = errors.Watch(open_fix, quiet=quiet)
    text, written, hurried = "", 0, False
    known = {s["function"]["name"] for s in specs}
    while True:     # no round limit: long jobs run until done, stopped by the user, or stuck
        if inbox:
            messages += inbox.take()        # what the user sent while we were working
        cutting = bool(fit and getattr(fit, "due", None) and fit.due(messages, specs))
        if cutting:
            yield {"type": "cut", "state": "start"}
        label = "Compressing the context: writing down what it needs to go on" if cutting else "Preparing the next step (memory)"
        sent = (yield from live.call(label, fit, messages, specs)) if fit else messages
        if cutting:
            yield dict(fit.last(), type="cut", state="done")
        if not rebuild:
            messages[:] = sent              # in place: the caller keeps the history for the next message
        body = {"messages": sent, "stream": True, "tools": specs, "stream_options": {"include_usage": True},
                "id_slot": 0}              # always the same server slot, so its saved prompt is reused
        if max_tokens:
            body["max_tokens"] = max_tokens
        forced = fit.force() if fit and getattr(fit, "force", None) else None
        if forced:
            body["tool_choice"] = forced
        calls: dict = {}
        lastsent.save(body)
        gap, text = bool(text), ""          # gap: it wrote something before the last tool step
        offered = [s["function"]["name"] for s in specs]
        known |= set(offered)
        screen = textcalls.Screen(known)    # tool calls written as text are not shown (12-21)
        reply = _turn(port, body, calls)
        thought, limit, long = [], int(getattr(fit, "think", 0) or 0) * (2 if hurried else 1), False
        for event in reply:
            if event["type"] == "reasoning" and limit:
                thought.append(event["text"])
                if not calls and not text and sum(map(len, thought)) > limit:
                    long = True
            if event["type"] == "content":
                text += event["text"]
                event = dict(event, text=screen.feed(event["text"]))
                if not event["text"]:
                    continue
                if gap and event["text"].strip():
                    gap = False
                    yield {"type": "content", "text": "\n\n"}   # keep "done.Next" from running together
            yield dict(event, ctx=ctx) if event["type"] == "usage" else event
            if long:
                break
            if inbox and inbox.waiting() and not calls:   # start again with the note (never mid tool request)
                break
        if inbox and inbox.waiting() and not calls:
            getattr(reply, "close", lambda: None)()      # also tells llama-server to stop
            if text:
                messages.append({"role": "assistant", "content": text})
            yield {"type": "content", "text": "\n\n"}
            continue                        # any half-asked tool is dropped, not run
        if long and not calls and not text:           # 12-21: 1 thought in 20 is longer than 2 minutes, and going round in circles is what makes them long
            getattr(reply, "close", lambda: None)()
            hurried = True
            messages.append({"role": "user", "content": "[check] From the app, not the user. You have been thinking about this one thing for a long time. Stop weighing it. The end of your "
                             "thoughts was:\n<<<\n" + "".join(thought)[-1500:] + "\n>>>\nTake the simplest way that does YOUR TASK NOW and call the tool for it. A mistake is no problem: "
                             "the app checks the result and you can put it right."})
            yield {"type": "status", "text": "It thought for very long: the app asked it to decide"}
            continue
        hurried = False
        shown = screen.rest()
        attempts, shown = textcalls.find(shown, known) if shown else ([], "")
        if shown.strip():
            if gap:
                gap = False
                yield {"type": "content", "text": "\n\n"}
            yield {"type": "content", "text": shown}
        if calls:
            written = 0
        elif attempts:
            whole, text = text, textcalls.find(text, known)[1]
            if written < MAX_TEXT_CALLS and not (inbox and getattr(inbox, "stopped", False)):
                written += 1
                messages += [{"role": "assistant", "content": whole}, {"role": "user", "content": textcalls.say(attempts, offered)}]
                text = ""
                continue
        if not calls and checks and not (getattr(fit, "busy", None) and fit.busy()):   # open steps: the plan runs the tests itself
            wrong = yield from checks.finish()
            if wrong:
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": wrong}]
                yield {"type": "content", "text": "\n\n"}
                continue
        if not calls:
            if fit and getattr(fit, "ending", None):       # plan mode: the plan decides whether this was the end
                stopped = inbox and getattr(inbox, "stopped", False)
                reminder, last = ("", "") if stopped else (yield from live.call("Checking the plan", fit.ending, text))
                if last:
                    yield {"type": "content", "text": last}
                if not reminder:
                    return
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": reminder}]
                yield {"type": "content", "text": "\n\n"}
                continue
            reminder = unfinished() if unfinished and (worked or must_finish) and not (inbox and getattr(inbox, "stopped", False)) else ""
            if not reminder:
                return
            told_times = told_times + 1 if reminder == told else 1
            told = reminder
            if told_times > MAX_SAME_REMINDER:      # nothing on the list moved: stop, do not push it around
                yield {"type": "content", "text": "\n\n(Some tasks are still unticked. I stopped here; say \"continue\" if there is more to do.)"}
                return
            if nudges >= MAX_NUDGES or total >= MAX_TOTAL_NUDGES:
                yield {"type": "content", "text": "\n\nI stopped before finishing. Say \"continue\", or tell me what to change."}
                return
            nudges, total = nudges + 1, total + 1
            messages += [{"role": "assistant", "content": text}, {"role": "user", "content": reminder}]
            yield {"type": "content", "text": "\n\n"}
            continue
        worked = True
        asked = [dict(calls[i], id=calls[i]["id"] or f"call_{len(messages)}_{i}") for i in sorted(calls)]
        asked.sort(key=lambda c: c["name"] in ("done", "stuck"))   # 12-20 reserve: done batched before write_file was judged first
        messages.append({"role": "assistant", "content": text, "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
            for c in asked]})
        for c in asked:
            args: dict = {}
            try:
                args = json.loads(c["arguments"] or "{}")
                if not isinstance(args, dict):
                    raise ValueError("Arguments must be a JSON object.")
                hand = c["name"] in getattr(fit, "hands", ())     # the trail's command desk: it asks for what really runs, also when it mended the command
                question = gate(c["name"], args) if gate and not hand else None
                if question:
                    answer = yield from approvals.wait(question)
                    if answer is not True:
                        denied = refused(question, answer)
                        yield {"type": "tool", "name": c["name"], "detail": "waiting for approval", "ok": False, "result": denied}
                        messages.append({"role": "tool", "tool_call_id": c["id"], "content": desk.label(c["name"], args, False, denied) if desk else denied})
                        continue
                if checks:
                    yield from checks.before(c["name"], args)
                what = str(args.get("command") or args.get("path") or args.get("query") or args.get("url") or "")[:80]
                result = yield from (fit.hand(c, args) if hand else live.call(f"Running {c['name']} {what}".strip(), execute, c["name"], args))
                ok = True
                if checks:
                    checks.after(c["name"], args)
            except NotRun as exc:             # refused or held back by the user's switches: not a fault
                result, ok = f"NOT RUN: {exc}", False
            except Exception as exc:          # a broken tool must never end the reply
                result, ok = f"ERROR: {exc}", False
                move = errors.advise(c["name"], args, result)
                result += f"\n{move}" if move else ""
            bare = _bare(c["arguments"])
            if ok and c["name"] + bare not in seen:     # something new was done
                seen.add(c["name"] + bare)
                nudges = 0
            args = args if isinstance(args, dict) else {}
            detail = " ".join(str(args[k]) for k in ("op", "name", "path") if args.get(k)) if c["name"] == "code" else str(args.get("plan") or args.get("command") or args.get("path") or args.get("query") or args.get("url") or args.get("text") or args.get("sql") or args.get("name") or args.get("answer") or args.get("why") or "")
            yield {"type": "tool", "name": c["name"], "detail": detail[:200], "ok": ok, "result": result[:600]}
            fault = not ok and not errors.harmless(c["name"], args, result)
            shown = result
            if desk:
                if rebuild:                    # the app's own runs are calls too: the same number in the answer and in the note (12-21)
                    desk.number = sum(1 for m in messages if m.get("role") == "tool")
                shown = desk.label(c["name"], args, ok, result)
                learned = yield from live.call("Thinking about what went wrong before", desk.after, c["name"], args, ok, result, fault)
                if learned:
                    shown += f"\n[{learned}]"
                    yield {"type": "tool", "name": "learning", "detail": learned.splitlines()[0][:200], "ok": not learned.startswith("("), "result": learned[:1500]}
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": shown})
            again = (c["name"], bare, result)
            same[again] = same.get(again, 0) + 1
            if not fault and same[again] >= MAX_SAME:
                yield {"type": "content", "text": f"\n\nI stopped: I was repeating {c['name']} and getting the same answer. "
                       "Tell me what to change." + _facts(fit)}
                return
            if c["name"] == "ask_for_help" and ok:
                yield {"type": "content", "text": result}
                return
            if ok and c["name"] in CHANGES and args.get("files") != []:     # something was fixed: earlier failures no longer count
                failures.clear()
                watch.clear()
            give_up = watch.result(c["name"], args, not fault, result)
            if fault:
                keys = [c["name"] + bare]                     # the same call again
                if c["name"] != "run_command":      # "exit code 1" alone says nothing about two different commands
                    keys.append(c["name"] + " " + result[:200])
                for key in keys:
                    failures[key] = failures.get(key, 0) + 1
                if give_up or max(failures[key] for key in keys) >= MAX_REPEATS:
                    yield {"type": "content", "text": "\n\n" + stuck(messages, c, result) + _facts(fit)}
                    return
        messages += watch.messages()
        stock = getattr(fit, "stock", None)
        if stock and not (inbox and inbox.waiting()) and stock.due(messages, specs):
            noted = yield from live.call("Taking stock: what was found, what is next", stock, messages, specs)
            if noted:
                messages.append({"role": "user", "content": noted})
                yield {"type": "tool", "name": "taking stock", "detail": f"{noted.count('Noted: ')} notes" + (", new steps" if "steps of its own" in noted or "task list" in noted else ""),
                       "ok": True, "result": noted.split("\n", 1)[-1][:3000]}
