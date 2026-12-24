"""Starts a Python file the way every normal Python does: the files beside it can be imported. The portable Python of the app does not look there (12-24: "python main.py" of a program with
several files could never start here, and the model repaired programs that were right). Its own lines do not stand in an error. Used only when the app's Python is the portable one."""
import os
import runpy
import sys
import traceback

if __name__ == "__main__":
    path = sys.argv[1]
    sys.argv = sys.argv[1:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    try:
        runpy.run_path(path, run_name="__main__")
    except Exception as exc:
        tb = exc.__traceback__
        while tb and (tb.tb_frame.f_code.co_filename == __file__ or "runpy" in tb.tb_frame.f_code.co_filename):
            tb = tb.tb_next
        traceback.print_exception(type(exc), exc, tb)
        sys.exit(1)
