"""CLI for local versioned task harnesses; no shell strings or permission grants."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import check, create, diff, diff_revisions, record_impact, revise, run, validate
from .storage import MAX_JSON, Tree, parse_json


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "create", "validate", "diff", "revise", "check", "run", "impact"):
        command = commands.add_parser(action)
        command.add_argument("pod", type=Path)
        if action in ("init", "create", "diff", "revise"):
            command.add_argument("--spec", type=Path, required=action != "diff")
            command.add_argument("--project", type=Path, required=action != "diff")
        if action == "diff":
            command.add_argument("--to-revision", type=int)
        if action == "impact":
            command.add_argument("--file", type=Path, required=True)
        if action in ("validate", "check", "run"):
            command.add_argument(
                "--impact", help="Explicit attributed assessment ID; not execution approval"
            )
        if action not in ("init", "create"):
            command.add_argument("--harness", required=True)
            command.add_argument("--revision", type=int, required=True)
        if action == "revise":
            command.add_argument("--reason", required=True)
            command.add_argument(
                "--change",
                action="append",
                choices=["operational", "scientific", "authority"],
                required=True,
            )
        if action in ("check", "run"):
            command.add_argument("--run-id", required=True)
            command.add_argument(
                "--runner",
                type=Path,
                help="Optional trusted runner adapter; the packaged runner is used by default",
            )
    args = parser.parse_args(argv)
    if args.action == "diff":
        if args.to_revision is not None:
            if args.spec is not None or args.project is not None:
                parser.error("saved-revision diff cannot include --spec/--project")
        elif args.spec is None or args.project is None:
            parser.error(
                "draft diff requires --spec and --project; otherwise provide --to-revision"
            )
    try:
        if getattr(args, "spec", None) is not None:
            path = args.spec.absolute()
            with Tree(path.parent) as tree:
                spec = parse_json(tree.read(path.name, MAX_JSON))
        if args.action in ("init", "create"):
            result = create(args.pod, spec, args.project)
        elif args.action == "validate":
            result = validate(args.pod, args.harness, args.revision, impact_id=args.impact)
        elif args.action == "impact":
            path = args.file.absolute()
            with Tree(path.parent) as tree:
                payload = parse_json(tree.read(path.name, MAX_JSON))
            result = record_impact(args.pod, args.harness, args.revision, payload)
        elif args.action == "diff" and args.to_revision is not None:
            result = diff_revisions(args.pod, args.harness, args.revision, args.to_revision)
        elif args.action in ("diff", "revise"):
            kw = {"reason": args.reason, "change": args.change} if args.action == "revise" else {}
            result = (diff if args.action == "diff" else revise)(
                args.pod, args.harness, args.revision, spec, args.project, **kw
            )
        else:
            result = (check if args.action == "check" else run)(
                args.pod,
                args.harness,
                args.revision,
                args.run_id,
                runner_path=args.runner,
                impact_id=args.impact,
            )
        print(json.dumps(result, indent=2, allow_nan=False))
        return (
            1
            if result.get("status") == "fail"
            else 3
            if result.get("status") == "not-assessed"
            else 0
        )
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        print("Pod harness: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
