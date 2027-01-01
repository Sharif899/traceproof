"""Detector calibration: measured precision, Wilson bounds, reliability.

Confidence is not a typed number in the proof report. Each detector class
is measured on a calibration set separate from sealed gates. A detector
whose Wilson lower bound does not clear the chosen threshold should give
uncertain with a suspected step in the shipped route. Until that routing
beats the legacy engine on a sealed set, calibration is reported and used
to label confidence, and the legacy engine remains fallback.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any


def wilson_lower(successes: int, total: int, z: float = 1.96) -> float | None:
    if total <= 0:
        return None
    p = successes / total
    denom = 1 + z * z / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
    return round(max(0.0, (centre - margin) / denom), 4)


def detector_precision(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rows carry expected_status, expected_step, actual_status,
    actual_step and actual_class. Precision means exact step among
    accusations of that class, with healthy false alarms counted wrong.
    """
    by_class: dict[str, dict[str, int]] = defaultdict(lambda: {"predicted": 0, "exact": 0, "false_alarms": 0})
    for row in rows:
        if row.get("actual_status") != "failure" or not row.get("actual_class"):
            continue
        entry = by_class[str(row["actual_class"])]
        entry["predicted"] += 1
        if row.get("expected_status") == "failure" and row.get("actual_step") == row.get("expected_step"):
            entry["exact"] += 1
        if row.get("expected_status") == "clean":
            entry["false_alarms"] += 1
    result: dict[str, Any] = {}
    for name, entry in sorted(by_class.items()):
        precision = round(entry["exact"] / entry["predicted"], 4) if entry["predicted"] else None
        lower = wilson_lower(entry["exact"], entry["predicted"])
        result[name] = {
            **entry,
            "precision_exact_step": precision,
            "wilson_95_lower": lower,
            "accuses_at_threshold_0_5": bool(lower is not None and lower >= 0.5),
        }
    return result


def reliability_buckets(rows: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "exact": 0})
    for row in rows:
        confidence = row.get("confidence")
        if confidence is None:
            continue
        low = min(0.9, int(float(confidence) * 10) / 10)
        key = f"{low:.1f} to {low + 0.1:.1f}"
        buckets[key]["total"] += 1
        if row.get("expected_status") == "failure" and row.get("actual_step") == row.get("expected_step"):
            buckets[key]["exact"] += 1
        elif row.get("expected_status") == "clean" and row.get("actual_status") == "clean":
            buckets[key]["exact"] += 1
    return {
        key: {**value, "accuracy": round(value["exact"] / value["total"], 4) if value["total"] else None}
        for key, value in sorted(buckets.items())
    }
