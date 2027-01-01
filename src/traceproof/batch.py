"""Batch judging for folders of recorded runs.

One bad file becomes an error row. It never stops the batch.
"""

from __future__ import annotations

import csv
import json
import re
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
    "run_position",
    "numbering",
    "failure_class",
    "confidence",
    "quote",
    "reason",
    "mode",
    "suspected_step",
    "causal_chain",
]


def _redact(text: str) -> str:
    text = re.sub(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]", text)
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{8,}", "Bearer [redacted]", text)
    text = re.sub(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b", "[redacted]", text)
    text = re.sub(r"\bsk-[A-Za-z0-9_-]{12,}\b", "[redacted]", text)
    return text


def batch_folder(folder: str | Path, out_dir: str | Path | None = None, numbering: str = "exclude_task") -> dict[str, Any]:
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
            run = load_run(str(path), numbering=numbering)
            if not run.steps and not run.task and not run.final_answer:
                raise ValueError("No usable steps, task or final answer in file. Not called clean.")
            verdict = judge(run, mode="file")
            rows.append(
                {
                    "file": relative,
                    "run_id": verdict.run_id,
                    "status": verdict.status,
                    "first_broken_step": verdict.first_broken_step,
                    "source_step": verdict.source_step,
                    "span_id": verdict.span_id,
                    "run_position": verdict.run_position,
                    "numbering": verdict.numbering,
                    "failure_class": verdict.failure_class,
                    "confidence": verdict.confidence,
                    "quote": _redact(verdict.quote),
                    "reason": _redact(verdict.reason),
                    "mode": verdict.mode,
                    "suspected_step": verdict.suspected_step,
                    "causal_chain": " > ".join(verdict.causal_chain),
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
                    "run_position": None,
                    "numbering": numbering,
                    "failure_class": "load_error",
                    "confidence": 0.0,
                    "quote": "",
                    "reason": str(exc)[:500],
                    "mode": "file",
                    "suspected_step": None,
                    "causal_chain": "",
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
            def csv_safe(value):
                text = "" if value is None else str(value)
                return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text
            writer.writerows({field: csv_safe(row.get(field, "")) for field in FIELDS} for row in rows)
        summary["results_json"] = str(target / "results.json")
        summary["results_csv"] = str(target / "results.csv")
    return summary
