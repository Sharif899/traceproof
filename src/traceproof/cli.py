"""Command line judge route for TraceProof."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .futureagi import build_evaluation_payload, futureagi_state, run_local_futureagi_check
from .loader import load_run
from .verdict import judge


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="traceproof", description="Find the first broken step in a recorded agent run.")
    parser.add_argument("run", help="JSON or JSON lines recorded agent run")
    parser.add_argument("--compare", help="Optional good run JSON for split point comparison")
    parser.add_argument("--futureagi", action="store_true", help="Run local Future AGI Agent Learning Kit check if installed")
    parser.add_argument("--payload", action="store_true", help="Include Future AGI evaluation payload in output")
    args = parser.parse_args(argv)
    try:
        run = load_run(args.run)
        comparison = load_run(args.compare) if args.compare else None
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}, indent=2))
        return 2
    verdict = judge(run, comparison)
    output = verdict.to_dict()
    output["source_shape"] = run.source_shape
    output["futureagi"] = futureagi_state()
    if args.payload:
        output["futureagi_payload"] = build_evaluation_payload(run, verdict)
    if args.futureagi:
        output["futureagi_local_check"] = run_local_futureagi_check(run, verdict)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if verdict.status in {"clean", "failure", "uncertain"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
