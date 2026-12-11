"""Copies the finished files into ai-base. Run from the ai-base folder."""
import shutil
from pathlib import Path

given = Path(__file__).parent / "given"
for source in sorted(given.rglob("*")):
    if source.is_file():
        target = Path(__file__).parent.parent / source.relative_to(given)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        print("copied", source.relative_to(given))
