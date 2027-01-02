"""Talks to llama-server with tools: model asks for a tool, we run it, repeat until it answers."""
from __future__ import annotations

import contextlib
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Iterator

from . import approvals, asker, errors, help_request, in_circles, lastsent, live, sendable, textcalls, usage
from .activity import ALONE
from .policy import NotRun

MAX_REPEATS = 3     # the same failing call or error this many times = stuck
MAX_SAME = 5        # the same call giving the same answer this many times = going in circles
CHANGES = {"write_file", "edit_file", "delete", "change_where"}
MAX_TEXT_CALLS = 3  # tool calls written as text: told so at most this many times in a row


def _turn(port: int, body: dict, calls: dict) -> Iterator[dict[str, Any]]:
    """One model reply. Yields text events and collects tool requests into *calls*."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=sendable.body(body),
                                 headers=asker.headers(), method="POST")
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
        raise ValueError(f"llama-server returned HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[-600:]}") from exc
    except OSError as exc:
        raise ValueError(f"Could not reach the model server: {exc}") from exc


def stuck(messages: list, call: dict, error: str) -> str:
    """The help request shown when the same call keeps failing."""
    goal = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"
                 and not str(m.get("content", "")).startswith(("[check]", "[app note]"))), "")
    text = help_request.build(goal.split("__NOTE__")[0].strip()[:300], "that step works", error[:600],
                              f"{call['name']} {call['arguments'][:300]} (kept failing)", "none",
                              about_app=bool(re.search(r"ai-agent|symphony|this app", goal, re.I)))
    return ("I am stuck: the same step kept failing. Press Copy and paste this to a helper AI.\n\n"
            "```text\n" + text + "\n```")


def refused(question: dict, answer: bool | None) -> str:
    """What the model is told when the user did not say yes."""
    if question.get("said") == "soft":
        return f"NOT RUN: {question['soft']}"
    if question.get("alone"):
        listed = f" It is on his list (number {question['hold']()})." if question.get("about") and question.get("hold") else ""
        return f"NOT RUN: {ALONE}.{listed} This is not an error. Do not wait and do not try it again. Go on with what needs no yes, and say at the end what is missing."
    reason = "The user says: later" if question.get("said") == "later" else "The user did not answer in time" if answer is None else "The user denied this"
    if question.get("note") and question.get("change"):
        return f"NOT RUN: not yet. The user does not say no, he wants it changed first. His words: \"{question['note']}\". Do it that way now: make the changed call."
    if question.get("note"):
        return f"NOT RUN: {reason} and says: \"{question['note']}\". This is not an error. Do what he says there; do not run it another way."
    if question.get("no"):                            # what a no means for this one (a new tool: go on without it)
        return f"NOT RUN: {reason}. {question['no']}"
    if answer is None and question.get("hold"):
        return (f"NOT RUN: {reason}. It is on their list now (number {question['hold']()}). This is not an error. Do not wait and do "
                "not try another way: go on with everything that does not depend on it, and mention it in your report.")
    return f"NOT RUN: {reason}. This is not an error and not a bug. Do not retry or try another way; ask the user what to do."


def run(port: int, messages: list, specs: list, execute: Callable[[str, dict], str],
        max_tokens: int | None = None, gate: Callable | None = None, ctx: int | None = None,
        fit=None, inbox=None, checks=None, desk=None, helper=None, between=None, eyes=None) -> Iterator[dict[str, Any]]:
    """messages: the whole history; what happens is added to it, so the caller has it afterwards (see transcript.py).
    fit: the chat as the model sees it, made anew from the history before each turn, and what happens when it wants to stop (see stack_chat.py).
    checks: looks after changed files and runs the project's tests (see checks.py).
    desk: labels every answer (see runner.py). helper: asks an outside model when it is stuck (see outside_help.py). between: what happens before each turn (switcher.Inside). eyes: puts the pictures of the chat into what is sent (picture_send.py)."""
    failures: dict[str, int] = {}
    same: dict[tuple, int] = {}
    watch, circles = errors.Watch({s["function"]["name"] for s in specs}), in_circles.Watch()
    text, written = "", 0
    known = {s["function"]["name"] for s in specs}
    while True:     # no round limit: long jobs run until done, stopped by the user, or stuck
        if inbox:
            messages += inbox.take()        # what the user sent while we were working
        if between:
            yield from between()
        cutting = bool(fit and fit.due(messages, specs))
        if cutting:
            yield {"type": "cut", "state": "start"}
        sent = (yield from live.call("Clearing the chat: it goes on with its place in the work" if cutting else "Preparing the next step", fit, messages, specs)) if fit else messages
        if cutting:
            yield dict(fit.last(), type="cut", state="done")
        body = {"messages": sent, "stream": True, "tools": specs, "stream_options": {"include_usage": True},
                "id_slot": 0}              # always the same server slot, so its saved prompt is reused
        if max_tokens:
            body["max_tokens"] = max_tokens
        calls: dict = {}
        lastsent.save(body)
        gap, text = bool(text), ""          # gap: it wrote something before the last tool step
        offered = [s["function"]["name"] for s in specs]
        known |= set(offered)
        screen = textcalls.Screen(known)    # tool calls written as text are not shown (12-21)
        reply, round_ = eyes.turn(lambda filled, body=body, calls=calls: _turn(port, {**body, "messages": filled}, calls), sent) if eyes else _turn(port, body, calls), False
        circles.new()
        for event in reply:
            if event["type"] == "content":
                text += event["text"]
                event = dict(event, text=screen.feed(event["text"]))
                if not event["text"]:
                    continue
                if gap and event["text"].strip():
                    gap = False
                    yield {"type": "content", "text": "\n\n"}   # keep "done.Next" from running together
            yield dict(event, ctx=ctx) if event["type"] == "usage" else event
            if inbox and inbox.waiting() and not calls:   # start again with the note (never mid tool request)
                break
            if event["type"] == "reasoning" and circles.feed(event["text"]) and not text and not calls:
                round_ = True
                break
        if inbox and inbox.waiting() and not calls:
            getattr(reply, "close", lambda: None)()      # also tells llama-server to stop
            if text:
                messages.append({"role": "assistant", "content": text})
            yield {"type": "content", "text": "\n\n"}
            continue                        # any half-asked tool is dropped, not run
        if round_:                          # thinking in circles: that thought is dropped, it goes on with what it knows
            getattr(reply, "close", lambda: None)()
            messages.append({"role": "user", "content": circles.say()})
            yield {"type": "status", "text": "It went round in circles in its thinking, so the app broke that off"}
            continue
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
        if not calls and checks and not (fit and fit.busy()):   # open steps: the stack looks at the tests itself
            wrong = yield from checks.finish()
            if wrong:
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": wrong}]
                yield {"type": "content", "text": "\n\n"}
                continue
        if not calls:
            if not fit:
                return
            stopped = inbox and getattr(inbox, "stopped", False)
            reminder, last = ("", "") if stopped else (yield from live.call("Looking whether everything is done", fit.ending, text))
            if last:
                yield {"type": "content", "text": last}
            if not reminder:
                return
            messages += [{"role": "assistant", "content": text}, {"role": "user", "content": reminder}]
            yield {"type": "content", "text": "\n\n"}
            continue
        asked = [dict(calls[i], id=calls[i]["id"] or f"call_{len(messages)}_{i}") for i in sorted(calls)]
        messages.append({"role": "assistant", "content": text, "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
            for c in asked]})
        kick = ""
        for c in asked:
            args, began = {}, 0.0
            try:
                args = json.loads(c["arguments"] or "{}")
                if not isinstance(args, dict):
                    raise ValueError("Arguments must be a JSON object.")
                hand = c["name"] in getattr(fit, "hands", ())     # the command desk: it asks for what really runs, also when it mended the command
                asked = c["name"] == "ask_contact" and helper      # he sees its exact text there (outside_help.py)
                question = gate(c["name"], args) if gate and not hand and not asked else None
                if question:
                    question.setdefault("reason", " ".join(str(args.get("why") or text or "").split())[-400:])      # what it said itself before the call
                    answer = yield from approvals.wait(question)
                    if answer is not True:
                        denied = refused(question, answer)
                        yield {"type": "tool", "name": c["name"], "detail": "waiting for approval", "ok": False, "result": denied}
                        messages.append({"role": "tool", "tool_call_id": c["id"], "content": desk.label(c["name"], args, False, denied) if desk else denied})
                        continue
                if checks:
                    yield from checks.before(c["name"], args)
                what = str(args.get("command") or args.get("path") or args.get("query") or args.get("url") or "")[:80]
                usual = lambda: fit.hand(c, args) if hand else live.call(f"Running {c['name']} {what}".strip(), execute, c["name"], args)
                asks = c["name"] == "ask_for_help" and helper and helper.can(why=" ".join(map(str, args.values())) if isinstance(args, dict) else "")
                began = time.monotonic()
                result = yield from (helper.contact(args) if asked else helper.hand(c, args, usual) if asks else usual())
                ok = True
                if checks:
                    checks.after(c["name"], args)
            except NotRun as exc:             # refused or held back by the user's switches: not a fault
                result, ok = f"NOT RUN: {exc}", False
            except Exception as exc:          # a broken tool must never end the reply
                result, ok = f"ERROR: {exc}", False
                move = errors.advise(c["name"], args, result, offered)
                result += f"\n{move}" if move else ""
            args = args if isinstance(args, dict) else {}
            detail = " ".join(str(args[k]) for k in ("op", "name", "path") if args.get(k)) if c["name"] == "code" else str(args.get("plan") or args.get("command") or args.get("path") or args.get("query") or args.get("url") or args.get("text") or args.get("sql") or args.get("name") or args.get("answer") or args.get("why") or "")
            yield {"type": "tool", "name": c["name"], "detail": detail[:200], "ok": ok, "result": result[:600], "took": round(time.monotonic() - began, 1) if began else 0, **({**desk.log.mark(), **({"say": desk.log.words[:300]} if desk.log.words else {})} if hasattr(desk, "log") else {})}
            fault = not ok and not errors.harmless(c["name"], args, result)
            shown = result
            if desk:
                desk.number = sum(m.get("role") == "tool" for m in messages)      # the app's own runs are calls too: the same number in the answer and in the note (12-21)
                shown = desk.label(c["name"], args, ok, result)
                learned = yield from live.call("Writing down how it went", desk.after, c["name"], args, ok, result, fault)
                if learned:
                    shown += f"\n[{learned}]"
                    yield {"type": "tool", "name": "learning", "detail": learned.splitlines()[0][:200], "ok": not learned.startswith("("), "result": learned[:1500]}
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": shown})
            again = (c["name"], c["arguments"], result)
            same[again] = same.get(again, 0) + 1
            if not fault and same[again] >= MAX_SAME:
                halt = f"\n\nI stopped: I was repeating {c['name']} and getting the same answer. Tell me what to change."
                if helper and helper.want(f"It repeats {c['name']} {c['arguments'][:300]} and gets the same answer each time: {result}", end=lambda halt=halt: halt, case="tool"):
                    same.clear()
                    continue
                yield {"type": "content", "text": halt}
                return
            if c["name"] == "ask_for_help" and ok and not (asks and helper.answered):
                yield {"type": "content", "text": result}
                return
            if ok and c["name"] in CHANGES and args.get("files") != []:     # something was fixed: earlier failures no longer count
                failures.clear()
                watch.clear()
            give_up = watch.result(c["name"], args, not fault, result)
            if fault:
                keys = [c["name"] + c["arguments"]]                     # the same call again
                if c["name"] != "run_command":      # "exit code 1" alone says nothing about two different commands
                    keys.append(c["name"] + " " + result[:200])
                for key in keys:
                    failures[key] = failures.get(key, 0) + 1
                if give_up or max(failures[key] for key in keys) >= (helper.tries() if helper else MAX_REPEATS):
                    other_way = "" if kick else fit.kept_failing(c["name"], result) if hasattr(fit, "kept_failing") else ""
                    if kick or other_way:
                        kick = kick or other_way
                        failures.clear()
                        watch.clear()
                        continue
                    if helper and helper.want(f"{c['name']} kept failing: {result}", end=lambda c=c, result=result: "\n\n" + stuck(messages, c, result), case="tool"):
                        failures.clear()
                        watch.clear()
                        continue
                    yield {"type": "content", "text": "\n\n" + stuck(messages, c, result)}
                    return
        messages += [{"role": "user", "content": kick}] if kick else watch.messages()
        if helper and helper.waiting:
            more, last = yield from helper.due()
            if last:
                yield {"type": "content", "text": last}
                return
            earlier = messages.pop()["content"] + "\n\n" if messages[-1].get("role") == "user" else ""      # the kick just above
            messages.append({"role": "user", "content": earlier + more})
