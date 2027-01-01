"""Batch judging for folders of recorded runs.

One bad file becomes an error row. It never stops the batch.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .loader import load_run
from .verdict import judge

SUPPORTED_SUFFIXES = {".json", ".jsonl", ".ndjson"}
FIELDS = [
    "file",
    "run_id",
    "status",
    "first_broken_step",
    "source_step",
    "span_id",
    "failure_class",
    "confidence",
    "quote",
    "reason",
    "mode",
]


def batch_folder(folder: str | Path, out_dir: str | Path | None = None) -> dict[str, Any]:
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"Batch folder does not exist: {root}")
    rows: list[dict[str, Any]] = []
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    for path in files:
        relative = str(path.relative_to(root))
        try:
            run = load_run(str(path))
            verdict = judge(run, mode="file")
            rows.append(
                {
                    "file": relative,
                    "run_id": verdict.run_id,
                    "status": verdict.status,
                    "first_broken_step": verdict.first_broken_step,
                    "source_step": verdict.source_step,
                    "span_id": verdict.span_id,
                    "failure_class": verdict.failure_class,
                    "confidence": verdict.confidence,
                    "quote": verdict.quote,
                    "reason": verdict.reason,
                    "mode": verdict.mode,
                }
            )
        except Exception as exc:  # Batch must survive malformed judge files.
            rows.append(
                {
                    "file": relative,
                    "run_id": path.stem,
                    "status": "error",
                    "first_broken_step": None,
                    "source_step": "",
                    "span_id": "",
                    "failure_class": "load_error",
                    "confidence": 0.0,
                    "quote": "",
                    "reason": str(exc)[:500],
                    "mode": "file",
                }
            )
    summary = {
        "folder": str(root),
        "total": len(rows),
        "clean": sum(row["status"] == "clean" for row in rows),
        "failure": sum(row["status"] == "failure" for row in rows),
        "uncertain": sum(row["status"] == "uncertain" for row in rows),
        "error": sum(row["status"] == "error" for row in rows),
        "results": rows,
    }
    if out_dir is not None:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
        (target / "results.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
        )
        with (target / "results.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows({field: row.get(field, "") for field in FIELDS} for row in rows)
        summary["results_json"] = str(target / "results.json")
        summary["results_csv"] = str(target / "results.csv")
    return summary
