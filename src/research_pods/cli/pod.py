"""Create pods and inspect saved recovery evidence."""

import argparse
import json
import sys
from pathlib import Path

from ..pod.recovery import RECORD_ERRORS, capture, initialize, inspect, markdown, now_utc, timestamp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser(
        "init", help="Create pod records and start the local dashboard; starts no agents/jobs"
    )
    init.add_argument("directory", type=Path)
    init.add_argument("--name", required=True)
    init.add_argument(
        "--no-dashboard", action="store_true", help="Create records only for headless/test use"
    )
    init.add_argument(
        "--open", action="store_true", help="Open the dashboard in the default browser"
    )
    cap = sub.add_parser("capture", help="Import saved wait_threads snapshots")
    cap.add_argument("--input", type=Path, required=True)
    cap.add_argument("--output", type=Path, required=True)
    cap.add_argument(
        "--observed-at", required=True, help="Actual retrieval time, including timezone"
    )
    show = sub.add_parser("show", help="Read observations and checkpoint hashes; writes nothing")
    show.add_argument("manifest", type=Path)
    show.add_argument("--format", choices=("json", "markdown"), default="markdown")
    show.add_argument("--now", help="Fixed ISO timestamp for deterministic inspection/tests")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            initialize(args.directory, args.name)
            print(args.directory / "pod.json")
            if not args.no_dashboard:
                from research_pods.web.server import launch

                print("Dashboard: " + launch(args.directory, open_browser=args.open)["url"])
        elif args.command == "capture":
            capture(args.input, args.output, args.observed_at)
            print(args.output)
        else:
            result = inspect(args.manifest, timestamp(args.now) if args.now else now_utc())
            print(
                json.dumps(result, indent=2, allow_nan=False)
                if args.format == "json"
                else markdown(result)
            )
    except RECORD_ERRORS as exc:
        print(f"Pod status: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
