"""One command evaluation harness.

Prints every local metric with counts and baselines. Set A is tuning data
after inspection. Sealed B and C are scored only when named explicitly,
once as gates, never tuned on. TRAIL and Who&When need local public data
paths and are reported only when supplied.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .benchmark import run_benchmark
from .evaluation import evaluate_generalisation
from .futureagi_self import evaluate_traceproof_itself, measure_gate_on_labelled_set
from .late_benchmark import score_late_benchmark


def evaluate_all(root: str | Path, sealed: str | None = None) -> dict[str, Any]:
    base = Path(root)
    benchmark = run_benchmark(base / "benchmark" / "cases.jsonl", base / "benchmark" / "labels.json")
    benchmark.pop("rows", None)
    benchmark.pop("misses", None)
    late = score_late_benchmark(base / "benchmark" / "late_cases.jsonl", base / "benchmark" / "late_labels.json")
    late.pop("rows", None)
    late.pop("misses", None)
    late.pop("false_alarm_rows", None)
    late["split_note"] = "Set A inspected during general rule fixes. Tuning and calibration data, not a sealed gate."
    result: dict[str, Any] = {
        "synthetic_benchmark": benchmark,
        "late_set_a_tuning": late,
        "healthy_invariance_long": evaluate_generalisation(),
        "futureagi_independent_labels": {
            key: value
            for key, value in evaluate_traceproof_itself(
                base / "benchmark" / "cases.jsonl", base / "benchmark" / "labels.json"
            ).items()
            if key != "rows"
        },
        "futureagi_accusation_gate": measure_gate_on_labelled_set(
            base / "benchmark" / "cases.jsonl", base / "benchmark" / "labels.json"
        ),
        "ship_gates": {
            "healthy_false_alarms_at_most_1_percent_on_500": "not proved on sealed healthy set yet",
            "heldout_exact_at_least_80_percent_above_baselines": "sealed gate pending",
            "late_within_10_points_of_early": "sealed gate pending",
            "invariance_at_least_98_percent": "see healthy_invariance_long generalisation result",
            "every_accusation_quote_in_cited_step": "quote gate in verdict path",
            "clean_clone_readme_commands": "parent fresh clone check after push",
        },
    }
    if sealed in {"b", "c"}:
        gate = score_late_benchmark(
            base / "benchmark" / f"sealed_{sealed}_cases.jsonl",
            base / "benchmark" / f"sealed_{sealed}_labels.json",
        )
        gate.pop("rows", None)
        gate.pop("misses", None)
        gate.pop("false_alarm_rows", None)
        gate["dataset"] = f"Sealed generated gate set {sealed.upper()}, scored once, do not tune on it"
        result[f"sealed_gate_{sealed}"] = gate
    return result


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(evaluate_all(root), indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
