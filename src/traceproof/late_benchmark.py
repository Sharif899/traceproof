"""Scorer for the separate late failure generator heldout set.

The generator lives in benchmark/late_generator.py and is never imported
by the engine. Labels stay in benchmark/late_labels.json and are read
only here, after each verdict is produced.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .loader import run_from_data
from .calibration import detector_precision, reliability_buckets
from .verdict import judge

ERROR_RE = re.compile(r"\b(error|failed|failure|exception|timeout|denied|rejected|503|permission)\b", re.I)
GROUPS = ("1-3", "4-10", ">10")


def _group(step: int | None) -> str:
    if step is None:
        return "none"
    if step <= 3:
        return "1-3"
    if step <= 10:
        return "4-10"
    return ">10"


def _baseline_first_error(data: dict[str, Any]) -> int | None:
    steps = data.get("steps") or []
    for index, step in enumerate(steps, start=1):
        if isinstance(step, dict) and ERROR_RE.search(json.dumps(step, default=str)):
            return int(step.get("step") or index)
    return 1 if steps else None


def score_late_benchmark(cases_path: str | Path, labels_path: str | Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in Path(cases_path).read_text(encoding="utf-8").splitlines() if line.strip()]
    labels_raw = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    labels = labels_raw.get("labels", labels_raw) if isinstance(labels_raw, dict) else labels_raw
    if isinstance(labels, list):
        labels = {str(item.get("case_id") or item.get("id")): item for item in labels}
    rows: list[dict[str, Any]] = []
    for data in cases:
        case_id = str(data.get("id") or data.get("run_id"))
        label = labels.get(case_id, {})
        verdict = judge(run_from_data(data))
        expected_step = label.get("first_broken_step")
        expected_status = {"faulty": "failure", "healthy": "clean"}.get(label.get("status"), label.get("status"))
        group = {"1_3": "1-3", "4_10": "4-10", "over_10": ">10"}.get(label.get("position_group"), label.get("position_group")) or _group(expected_step)
        rows.append({
            "case_id": case_id,
            "kind": label.get("kind") or data.get("metadata", {}).get("kind", ""),
            "position_group": group,
            "expected_status": expected_status,
            "expected_step": expected_step,
            "expected_class": label.get("failure_class"),
            "actual_status": verdict.status,
            "actual_step": verdict.first_broken_step,
            "actual_class": verdict.failure_class,
            "suspected_step": verdict.suspected_step,
            "exact": expected_status == "failure" and verdict.status == "failure" and verdict.first_broken_step == expected_step,
            "baseline_first_step_exact": expected_status == "failure" and expected_step == 1,
            "baseline_first_error_exact": expected_status == "failure" and _baseline_first_error(data) == expected_step,
            "false_alarm": expected_status == "clean" and verdict.status == "failure",
            "confidence": verdict.confidence,
            "quote_ok": bool(verdict.quote) if verdict.status == "failure" else None,
            "run_length": len(data.get("steps") or []),
        })
    failures = [row for row in rows if row["expected_status"] == "failure"]
    healthy = [row for row in rows if row["expected_status"] == "clean"]
    tool_free = [row for row in healthy if row["kind"] == "tool_free" or row["position_group"] == "tool_free"]
    by_group: dict[str, Any] = {}
    for group in GROUPS:
        subset = [row for row in failures if row["position_group"] == group]
        by_group[group] = {
            "total": len(subset),
            "exact": sum(row["exact"] for row in subset),
            "baseline_first_step_exact": sum(row["baseline_first_step_exact"] for row in subset),
            "baseline_first_error_exact": sum(row["baseline_first_error_exact"] for row in subset),
            "beats_both_baselines": bool(subset) and sum(row["exact"] for row in subset) > sum(row["baseline_first_step_exact"] for row in subset) and sum(row["exact"] for row in subset) > sum(row["baseline_first_error_exact"] for row in subset),
        }
    return {
        "dataset": "TraceProof late failure generator heldout, synthetic, labels separate",
        "cases_sha256": hashlib.sha256(Path(cases_path).read_bytes()).hexdigest(),
        "labels_sha256": hashlib.sha256(Path(labels_path).read_bytes()).hexdigest(),
        "total": len(rows),
        "failure_total": len(failures),
        "healthy_total": len(healthy),
        "exact": sum(row["exact"] for row in failures),
        "baseline_first_step_exact": sum(row["baseline_first_step_exact"] for row in failures),
        "baseline_first_error_exact": sum(row["baseline_first_error_exact"] for row in failures),
        "by_position_group": by_group,
        "healthy_status_counts": dict(Counter(row["actual_status"] for row in healthy)),
        "healthy_false_alarms": sum(row["false_alarm"] for row in healthy),
        "healthy_false_alarm_rate": round(sum(row["false_alarm"] for row in healthy) / len(healthy), 4) if healthy else None,
        "tool_free_total": len(tool_free),
        "tool_free_status_counts": dict(Counter(row["actual_status"] for row in tool_free)),
        "tool_free_false_alarms": sum(row["false_alarm"] for row in tool_free),
        "gate_beats_both_baselines_every_group": all(item["beats_both_baselines"] for item in by_group.values()),
        "by_failure_class": {
            name: {"total": len(subset), "exact": sum(row["exact"] for row in subset)}
            for name in sorted({str(row["expected_class"]) for row in failures})
            for subset in [[row for row in failures if str(row["expected_class"]) == name]]
        },
        "by_run_length": {
            name: {"total": len(subset), "exact": sum(row["exact"] for row in subset), "false_alarms": sum(row["false_alarm"] for row in subset)}
            for name, subset in {
                "5_to_10": [row for row in rows if row["run_length"] <= 10],
                "11_to_30": [row for row in rows if 11 <= row["run_length"] <= 30],
                "over_30": [row for row in rows if row["run_length"] > 30],
            }.items()
        },
        "detector_precision": detector_precision(rows),
        "reliability_buckets": reliability_buckets(rows),
        "uncertain_failure_misses": sum(row["actual_status"] == "uncertain" for row in failures),
        "uncertain_healthy": sum(row["actual_status"] == "uncertain" for row in healthy),
        "misses": [row for row in failures if not row["exact"]][:50],
        "false_alarm_rows": [row for row in healthy if row["false_alarm"]][:50],
        "rows": rows,
    }
