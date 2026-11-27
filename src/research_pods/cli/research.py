"""Record or inspect a pod's research decisions without making model calls."""

import argparse
import json
import sys
from pathlib import Path

from research_pods._json import reject_constant, unique_object
from research_pods.research.ledger import (
    OPERATIONS,
    apply,
    audit_brief,
    load,
    memory_query,
    read_regular,
    view,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["show", "audit-brief", "memory-query", *OPERATIONS])
    parser.add_argument("pod", type=Path)
    parser.add_argument(
        "--file", type=Path, help="JSON contribution; original evidence stays in its existing files"
    )
    parser.add_argument(
        "--at", type=int, help="Expected ledger revision from show; stale edits fail"
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Show revision, question and counts without evidence scans or history",
    )
    parser.add_argument("--request", help="Exact audit request ID for audit-brief")
    parser.add_argument("--question", help="Exact question snapshot ID for memory-query")
    parser.add_argument("--kind", choices=["all", "scientific", "operational"])
    parser.add_argument("--limit", type=int, help="Maximum memory records, default 10")
    parser.add_argument("--max-chars", type=int, help="Whole-record text budget, default 12000")
    args = parser.parse_args(argv)
    try:
        if (
            any(v is not None for v in (args.question, args.kind, args.limit, args.max_chars))
            and args.action != "memory-query"
        ):
            parser.error("memory filters apply only to memory-query")
        if args.request and args.action != "audit-brief":
            parser.error("--request applies only to audit-brief")
        if args.action == "memory-query":
            if args.request or args.compact or args.file or args.at is not None:
                parser.error("memory-query accepts only its read filters")
            result = memory_query(
                args.pod,
                question=args.question,
                kind=args.kind or "all",
                limit=args.limit if args.limit is not None else 10,
                max_chars=args.max_chars if args.max_chars is not None else 12000,
            )
        elif args.action == "audit-brief":
            if not args.request or args.compact or args.file or args.at is not None:
                parser.error("audit-brief requires --request and accepts no write options")
            result = audit_brief(args.pod, args.request)
        elif args.action == "show":
            if args.compact:
                state = load(args.pod)
                current = state["directions"][-1] if state["directions"] else None
                result = {
                    "revision": state["revision"],
                    "question": {
                        k: current[k]
                        for k in (
                            "id",
                            "question",
                            "question_key",
                            "question_revision",
                            "parent_direction_id",
                        )
                        if k in current
                    }
                    if current
                    else None,
                    "counts": {
                        key: len(value) for key, value in state.items() if isinstance(value, list)
                    },
                    "scope": "Compact index only; source health and interpretations were not inspected.",
                }
            else:
                result = view(args.pod)
        else:
            if args.compact:
                parser.error("--compact applies only to show")
            if args.file is None or args.at is None:
                parser.error("writes require --file and --at")
            result = apply(
                args.pod,
                args.action,
                json.loads(
                    read_regular(args.file).decode("utf-8"),
                    object_pairs_hook=unique_object,
                    parse_constant=reject_constant,
                ),
                args.at,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
