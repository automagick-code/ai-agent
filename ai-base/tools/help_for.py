"""Prints only one flag's entry from catalog/llama-help.txt.  Use: python tools/help_for.py --ctx-size"""
import re
import sys
from pathlib import Path

HELP = Path(__file__).resolve().parent.parent / "catalog" / "llama-help.txt"


def entry_for(flag: str, text: str) -> str:
    blocks = re.split(r"\n(?=-)", text.replace("\r", ""))
    wanted = re.compile(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])")
    return "\n".join(b.strip() for b in blocks if wanted.search(b.split("  ")[0] + " " + b[:80]))


if __name__ == "__main__":
    if len(sys.argv) != 2 or not HELP.is_file():
        sys.exit("Give one flag, and put llama-help.txt in the catalog folder.")
    print(entry_for(sys.argv[1], HELP.read_text(encoding="utf-8", errors="replace")) or "Not found")
