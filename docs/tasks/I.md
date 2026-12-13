# Task I: the run log must not hide errors
Read only: core\runlog.py, tests\test_runlog.py.
Problem: "except Exception: pass" around the event loop swallows model and tool errors, so replies
just stop.
Change:
1. record(): if the event stream raises, note the error for the log and RAISE it again. Write the log in
   a "finally" block.
2. Failed tools (type "tool", ok False) are added to errors (that branch is currently never reached).
3. Read and write the file with encoding="utf-8".
4. Add a test: an events generator that raises ValueError still raises it, and the log contains it.
User checks: nothing to click. After a chat, docs\last-run.md exists and shows your message.
