import sys
import os

sys.path.insert(0, r"C:\Users\Ghost\ai-agent")
sys.path.insert(0, r"C:\Users\Ghost\ai-agent\ai-base")

import unittest

# Set env so agent_memory knows the project root
os.environ["AGENT_ROOT"] = r"C:\Users\Ghost\ai-agent"

loader = unittest.TestLoader()
suite = loader.discover("C:\\Users\\Ghost\\ai-agent\\ai-base\\tasks", pattern="test_longtask.py")
runner = unittest.TextTestRunner(verbosity=2)
runner.run(suite)
