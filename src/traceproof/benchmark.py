"""Measured benchmark for TraceProof synthetic development cases.

Labels live outside cases and are never read by the judging engine. Metrics
are development evidence only, not a claim about unseen judge trajectories.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .loader import run_from_data
from .verdict import judge


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def run_benchmark(cases_path: str | Path, labels_path: str | Path) -> dict[str, Any]:
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    rows = []
    for line in Path(cases_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        data = json.loads(line)
        run = run_from_data(data)
        verdict = judge(run)
        expected = labels[data["run_id"]]
        cited = next((step for step in run.steps if step.number == verdict.first_broken_step), None)
        cited_text = " ".join([cited.name, cited.error, str(cited.input), str(cited.output)]) if cited else ""
        evidence_ok = bool(verdict.quote and verdict.quote[:80] in cited_text) if verdict.status == "failure" else True
        rows.append(
            {
                "run_id": data["run_id"],
                "expected_status": expected["status"],
                "actual_status": verdict.status,
                "expected_step": expected.get("first_broken_step"),
                "actual_step": verdict.first_broken_step,
                "expected_class": expected.get("failure_class"),
                "actual_class": verdict.failure_class,
                "confidence": verdict.confidence,
                "evidence_ok": evidence_ok,
                "split": "heldout" if int(hashlib.sha256(data["run_id"].encode()).hexdigest(), 16) % 2 else "tuning",
                "quote": verdict.quote,
                "quote_ok": evidence_ok if verdict.status == "failure" else None,
                "baseline_first_error_step": next((step.number for step in run.steps if step.error or step.status in {"error", "failed", "timeout", "rejected", "denied", "cancelled"}), None),
                "baseline_first_step": run.steps[0].number if run.steps else None,
            }
        )
    total = len(rows)
    failure_rows = [row for row in rows if row["expected_status"] == "failure"]
    clean_rows = [row for row in rows if row["expected_status"] == "clean"]
    uncertain_rows = [row for row in rows if row["expected_status"] == "uncertain"]
    predicted_failure = [row for row in rows if row["actual_status"] == "failure"]
    true_positive = [row for row in failure_rows if row["actual_status"] == "failure"]
    false_positive = [row for row in predicted_failure if row["expected_status"] != "failure"]
    false_negative = [row for row in failure_rows if row["actual_status"] != "failure"]
    bins = []
    for low, high in ((0.5, 0.7), (0.7, 0.85), (0.85, 0.95), (0.95, 1.01)):
        in_bin = [row for row in rows if low <= row["confidence"] < high]
        correct = [
            row
            for row in in_bin
            if row["actual_status"] == row["expected_status"]
            and row["actual_step"] == row["expected_step"]
            and row["actual_class"] == row["expected_class"]
        ]
        bins.append(
            {
                "range": f"{low:.2f} to {min(high, 1.0):.2f}",
                "count": len(in_bin),
                "exact_correct": len(correct),
                "accuracy": _rate(len(correct), len(in_bin)),
                "mean_confidence": round(
                    sum(row["confidence"] for row in in_bin) / len(in_bin), 4
                )
                if in_bin
                else None,
            }
        )
    return {
        "dataset": "synthetic development benchmark, labels separate from cases",
        "total": total,
        "status_counts": dict(Counter(row["expected_status"] for row in rows)),
        "exact_accuracy": _rate(
            sum(
                row["actual_status"] == row["expected_status"]
                and row["actual_step"] == row["expected_step"]
                and row["actual_class"] == row["expected_class"]
                for row in rows
            ),
            total,
        ),
        "first_failure_accuracy": _rate(
            sum(row["actual_step"] == row["expected_step"] for row in failure_rows),
            len(failure_rows),
        ),
        "classification_accuracy": _rate(
            sum(row["actual_class"] == row["expected_class"] for row in failure_rows),
            len(failure_rows),
        ),
        "false_positive_rate": _rate(len(false_positive), len(clean_rows) + len(uncertain_rows)),
        "false_negative_rate": _rate(len(false_negative), len(failure_rows)),
        "precision": _rate(len(true_positive), len(predicted_failure)),
        "recall": _rate(len(true_positive), len(failure_rows)),
        "evidence_citation_accuracy": _rate(
            sum(row["evidence_ok"] for row in rows if row["expected_status"] != "clean"),
            len(failure_rows) + len(uncertain_rows),
        ),
        "clean_recognition": _rate(
            sum(row["actual_status"] == "clean" for row in clean_rows), len(clean_rows)
        ),
        "uncertainty_accuracy": _rate(
            sum(row["actual_status"] == "uncertain" for row in uncertain_rows),
            len(uncertain_rows),
        ),
        "calibration_bins": bins,
        "split_counts": dict(Counter(row["split"] for row in rows)),
        "heldout_exact_accuracy": _rate(sum(row["actual_status"] == row["expected_status"] and row["actual_step"] == row["expected_step"] and row["actual_class"] == row["expected_class"] for row in rows if row["split"] == "heldout"), sum(row["split"] == "heldout" for row in rows)),
        "tuning_exact_accuracy": _rate(sum(row["actual_status"] == row["expected_status"] and row["actual_step"] == row["expected_step"] and row["actual_class"] == row["expected_class"] for row in rows if row["split"] == "tuning"), sum(row["split"] == "tuning" for row in rows)),
        "quote_verified_rate": _rate(sum(row["quote_ok"] for row in predicted_failure), len(predicted_failure)),
        "uncertain_count": sum(row["actual_status"] == "uncertain" for row in rows),
        "uncertain_scored_as_miss_accuracy": _rate(sum(row["actual_status"] == row["expected_status"] and row["actual_step"] == row["expected_step"] for row in rows), total),
        "uncertain_scored_as_clean_accuracy": _rate(sum((row["actual_status"] == row["expected_status"] or (row["actual_status"] == "uncertain" and row["expected_status"] == "clean")) and row["actual_step"] == row["expected_step"] for row in rows), total),
        "baseline_first_error_exact_step": _rate(sum(row["baseline_first_error_step"] == row["expected_step"] for row in failure_rows), len(failure_rows)),
        "baseline_first_step_exact_step": _rate(sum(row["baseline_first_step"] == row["expected_step"] for row in failure_rows), len(failure_rows)),
        "misses": [
            row
            for row in rows
            if not (
                row["actual_status"] == row["expected_status"]
                and row["actual_step"] == row["expected_step"]
                and row["actual_class"] == row["expected_class"]
            )
        ],
        "rows": rows,
    }
