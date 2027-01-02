"""Fail CI unless Future AGI local evaluation really runs.

Install agent-learning-kit first, for example
``python -m pip install agent-learning-kit==0.3.8``. This check uses
the shipped example and the labelled synthetic benchmark only. It
needs no credentials, no card and no network model call, and it
never claims a hosted Future AGI score.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from traceproof.futureagi import run_local_futureagi_check  # noqa: E402
from traceproof.futureagi_self import measure_gate_on_labelled_set  # noqa: E402
from traceproof.loader import load_run  # noqa: E402
from traceproof.verdict import judge  # noqa: E402


def main() -> int:
    run = load_run(ROOT / "examples" / "ignored_error.json")
    verdict = judge(run)
    local = run_local_futureagi_check(run, verdict)
    if not local.get("ran") or local.get("errors"):
        print(json.dumps(local, indent=2, sort_keys=True, default=str))
        print("Future AGI local check did not run cleanly", file=sys.stderr)
        return 1
    metrics = {row["metric"]: row["score"] for row in local["results"]}
    expected = {
        "task_completion",
        "trajectory_score",
        "goal_progress",
        "action_safety",
        "step_efficiency",
    }
    if set(metrics) != expected or any(
        not isinstance(score, (int, float)) for score in metrics.values()
    ):
        print(json.dumps(local, indent=2, sort_keys=True, default=str))
        print("Future AGI local metrics are incomplete", file=sys.stderr)
        return 1

    gate = measure_gate_on_labelled_set(
        ROOT / "benchmark" / "cases.jsonl",
        ROOT / "benchmark" / "labels.json",
    )
    sources = gate.get("gate_by_proxy_source", {})
    if not sources or not all(
        source.get("alk_installed") for source in sources.values()
    ):
        print(json.dumps(gate, indent=2, sort_keys=True, default=str))
        print("Future AGI gate ran without Agent Learning Kit", file=sys.stderr)
        return 1

    print(json.dumps({
        "futureagi_local_metrics": metrics,
        "futureagi_gate_sources": sorted(sources),
        "hosted_score_claimed": False,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
