"""Entry point for the local model launcher and read-only resource report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resource_report import ReportError, build_report, render_text


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the local chat app or inspect model/runtime resources.")
    parser.add_argument("--report-resources", action="store_true", help="Build a read-only model and hardware report; does not launch inference.")
    parser.add_argument("--goal", choices=("fit_headroom", "speed_memory", "maximum_safe_context"), default="fit_headroom", help="Recommendation view to include in the report.")
    parser.add_argument("--reserve-percent", type=int, default=20, help="VRAM headroom percent for fit targets (0-50).")
    parser.add_argument("--format", choices=("json", "text"), default="json", help="Resource report output format.")
    args = parser.parse_args(argv)
    if args.report_resources:
        try:
            report = build_report(args.goal, args.reserve_percent)
        except (ReportError, OSError, ValueError) as exc:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 2
        print(json.dumps(report, indent=2, ensure_ascii=False) if args.format == "json" else render_text(report))
        return 0
    if argv is None and len(sys.argv) > 1:
        parser.error("--goal, --reserve-percent, and --format require --report-resources")
    if argv is not None and len(argv) > 0:
        parser.error("--goal, --reserve-percent, and --format require --report-resources")
    from gui import launch_app

    launch_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
