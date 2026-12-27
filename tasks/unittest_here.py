"""Runs unittest with the current folder on the import path (12-21: the portable Python's ._pth file ignores the current folder,
so "python -m unittest discover -s tests" could not import the module next to tests/ when tests/ has no __init__.py)."""
import os
import sys
import unittest

if __name__ == "__main__":
    sys.path.insert(0, os.getcwd())
    unittest.main(module=None, argv=["python -m unittest", *sys.argv[1:]])
