"""Real TrajectDB client for TraceProof.

Pinned server version for proof and judge instructions: v1.14.2.
The client uses only the Python standard library. Keys come from
environment variables and are never printed.

Block 4: load a whole folder, including a full real dataset folder such
as Who&When, ingest every run as spans, read every trace back, run named
candidate queries, select investigator windows for long runs, DIFF a good
run against a bad run of the same task where one exists, and measure what
TrajectDB adds. Ground truth label fields are stripped before a run is
built, so labels never enter spans, queries or verdicts. Labels may be
passed separately to the measurement for scoring only.

Run it directly, for example:
  TRAJECTDB_URL=http://127.0.0.1:4318 TRAJECTDB_API_KEY=... \\
    python -m traceproof.trajectdb_client datasets/whowhen/Who\\&When
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterable

from .batch import SUPPORTED_SUFFIXES
from .loader import load_run, run_from_data
from dataclasses import replace

from .models import Run
from .trajectdb import atql_query, candidate_queries, investigator_windows
from .verdict import judge

TRAJECTDB_VERSION = "v1.14.2"
DEFAULT_URL = "http://127.0.0.1:4318"
LABEL_FIELDS = (
    "mistake_step",
    "mistake_agent",
    "mistake_reason",
    "is_correct",
    "is_corrected",
    "ground_truth",
    "mistake_type",
    "labels",
)
LONG_RUN_STEPS = 25


def _hex_id(value: str, length: int) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:length]


def trace_id_for(run_id: str) -> str:
    return _hex_id(run_id, 32)


def run_to_spans(run: Run) -> list[dict[str, Any]]:
    trace_id = trace_id_for(run.run_id)
    metadata_json = json.dumps(
        {k: v for k, v in (run.metadata or {}).items() if k not in LABEL_FIELDS and not str(k).startswith("_")},
        sort_keys=True,
        default=str,
    )[:4000]
    spans: list[dict[str, Any]] = []
    base_ns = 1_700_000_000_000_000_000
    for step in run.steps:
        kind = {"tool": "TOOL", "llm": "LLM", "agent": "AGENT"}.get(step.kind, "AGENT")
        status = "ERROR" if step.error or step.status in {"error", "failed", "timeout", "rejected", "denied", "cancelled"} else "OK"
        spans.append(
            {
                "trace_id": trace_id,
                "span_id": _hex_id(f"{run.run_id}:{step.number}:{step.event_id}", 16),
                "parent_span_id": _hex_id(f"{run.run_id}:parent:{step.parent_id}", 16) if step.parent_id else None,
                "project_id": "traceproof",
                "agent_name": "traceproof_recorded_agent",
                "name": step.name or step.kind,
                "kind": kind,
                "tool_name": step.name if kind == "TOOL" else None,
                "status": status,
                "status_message": step.error or None,
                "step_index": step.number,
                "start_ns": base_ns + step.number * 1_000_000,
                "end_ns": base_ns + step.number * 1_000_000 + 500_000,
                "input_text": json.dumps(step.input, sort_keys=True, default=str) if step.input not in (None, "") else None,
                "output_text": step.output if isinstance(step.output, str) else json.dumps(step.output, sort_keys=True, default=str) if step.output not in (None, "") else None,
                "tool_args": json.dumps(step.input, sort_keys=True, default=str) if kind == "TOOL" else None,
                "tool_result": json.dumps(step.output, sort_keys=True, default=str) if kind == "TOOL" and step.output not in (None, "") else None,
                "attributes": {
                    "traceproof_run_id": run.run_id,
                    "traceproof_task": run.task,
                    "traceproof_final_answer": run.final_answer,
                    "traceproof_source_step": step.source_step or str(step.number),
                    "traceproof_original_kind": step.kind,
                    "traceproof_original_status": step.status,
                    "traceproof_metadata": metadata_json,
                    "traceproof_input_schema": json.dumps(step.raw.get("input_schema"), sort_keys=True, default=str)
                    if isinstance(step.raw, dict) and step.raw.get("input_schema") is not None
                    else None,
                    "traceproof_output_schema": json.dumps(step.raw.get("output_schema"), sort_keys=True, default=str)
                    if isinstance(step.raw, dict) and step.raw.get("output_schema") is not None
                    else None,
                },
            }
        )
    if run.final_answer and not any(step.kind in {"llm", "agent"} and step.output == run.final_answer for step in run.steps):
        number = len(run.steps) + 1
        spans.append(
            {
                "trace_id": trace_id,
                "span_id": _hex_id(f"{run.run_id}:final", 16),
                "project_id": "traceproof",
                "agent_name": "traceproof_recorded_agent",
                "name": "final_answer",
                "kind": "LLM",
                "status": "OK",
                "step_index": number,
                "start_ns": base_ns + number * 1_000_000,
                "end_ns": base_ns + number * 1_000_000 + 500_000,
                "output_text": run.final_answer,
                "attributes": {
                    "traceproof_run_id": run.run_id,
                    "traceproof_task": run.task,
                    "traceproof_final_answer": run.final_answer,
                    "traceproof_source_step": str(number),
                    "traceproof_original_kind": "llm",
                    "traceproof_metadata": metadata_json,
                    "traceproof_synthetic_final": "true",
                },
            }
        )
    return spans


class TrajectDBClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, timeout: float = 30.0):
        self.base_url = (base_url or os.getenv("TRAJECTDB_URL") or DEFAULT_URL).rstrip("/")
        self.api_key = api_key or os.getenv("TRAJECTDB_API_KEY") or os.getenv("TRAJECTDB_ADMIN_KEY") or ""
        self.timeout = timeout

    def _request(self, method: str, path: str, payload: Any | None = None) -> Any:
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if self.api_key:
            request.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode(errors="replace")[:500]
            raise RuntimeError(f"TrajectDB {method} {path} failed with HTTP {exc.code}: {body}") from exc
        except OSError as exc:
            raise RuntimeError(f"TrajectDB is not reachable at {self.base_url}: {exc}") from exc

    def ready(self) -> Any:
        return self._request("GET", "/readyz")

    def ingest_spans(self, spans: list[dict[str, Any]], chunk: int = 500) -> int:
        sent = 0
        for start in range(0, len(spans), max(1, chunk)):
            batch = spans[start : start + chunk]
            self._request("POST", "/api/v1/spans/batch", {"spans": batch})
            sent += len(batch)
        return sent

    def ingest_run(self, run: Run) -> dict[str, Any]:
        spans = run_to_spans(run)
        sent = self.ingest_spans(spans)
        return {"trace_id": trace_id_for(run.run_id), "spans_sent": sent, "response": {"ingested": sent}}

    def read_spans(self, trace_id: str) -> list[dict[str, Any]]:
        result = self._request("GET", f"/api/v1/traces/{trace_id}/spans")
        if isinstance(result, list):
            return result
        if isinstance(result, dict):
            for key in ("spans", "rows", "data"):
                if isinstance(result.get(key), list):
                    return result[key]
        raise RuntimeError("TrajectDB read back did not return a span list")

    def read_spans_wait(self, trace_id: str, expected: int, attempts: int = 40) -> list[dict[str, Any]]:
        spans: list[dict[str, Any]] = []
        last_error: Exception | None = None
        for _ in range(attempts):
            try:
                spans = self.read_spans(trace_id)
                if len(spans) >= expected:
                    return spans
            except Exception as exc:  # ingest can be briefly asynchronous
                last_error = exc
            time.sleep(0.25)
        if not spans and last_error is not None:
            raise RuntimeError(f"TrajectDB read back returned no spans: {last_error}")
        return spans

    def query(self, sql: str) -> Any:
        return self._request("POST", "/api/v1/query", {"query": sql})

    def candidate_query(self) -> Any:
        return self.query(candidate_queries()["error_then_llm_traces"].replace("LIMIT 100000", "LIMIT 20"))

    def run_candidate_queries(self) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for name, sql in candidate_queries().items():
            started = time.perf_counter()
            try:
                result = self.query(sql)
                rows = result.get("rows") if isinstance(result, dict) else None
                results[name] = {
                    "query": sql,
                    "row_count": result.get("row_count", len(rows) if isinstance(rows, list) else None)
                    if isinstance(result, dict)
                    else None,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                    "server_elapsed_ms": result.get("elapsed_ms") if isinstance(result, dict) else None,
                    "rows_sample": rows[:5] if isinstance(rows, list) else None,
                }
            except Exception as exc:
                results[name] = {"query": sql, "error": str(exc)[:500]}
        return results

    def diff(self, trace_a: str, trace_b: str) -> Any:
        return self.query(f"DIFF TRAJECTORIES '{trace_a}' VS '{trace_b}';")

    def query_rows(self, sql: str) -> list[dict[str, Any]]:
        result = self.query(sql)
        if isinstance(result, dict) and isinstance(result.get("rows"), list):
            return [row for row in result["rows"] if isinstance(row, dict)]
        if isinstance(result, list):
            return [row for row in result if isinstance(row, dict)]
        return []


def spans_to_run(spans: list[dict[str, Any]], fallback_run_id: str = "trajectdb_run") -> Run:
    attrs: dict[str, Any] = {}
    for span in spans:
        if isinstance(span.get("attributes"), dict):
            attrs.update(span["attributes"])
    # The synthetic final answer span carries the final answer only. It is
    # not a recorded step, so it must not shift step numbers on read back.
    recorded = [
        span
        for span in spans
        if not (isinstance(span.get("attributes"), dict) and span["attributes"].get("traceproof_synthetic_final"))
    ]
    metadata: dict[str, Any] = {}
    raw_metadata = attrs.get("traceproof_metadata")
    if isinstance(raw_metadata, str) and raw_metadata:
        try:
            parsed = json.loads(raw_metadata)
            if isinstance(parsed, dict):
                metadata = {k: v for k, v in parsed.items() if k not in LABEL_FIELDS}
        except json.JSONDecodeError:
            metadata = {}
    data = {
        "run_id": attrs.get("traceproof_run_id") or fallback_run_id,
        "task": attrs.get("traceproof_task") or "",
        "final_answer": attrs.get("traceproof_final_answer") or "",
        "metadata": metadata,
        "spans": recorded,
    }
    run = run_from_data(data)
    # Restore original step kinds and source steps from span attributes,
    # ordered by step_index, so read back judging sees the recorded run.
    ordered = sorted(recorded, key=lambda span: span.get("step_index") or 0)
    if len(ordered) == len(run.steps):
        steps = []
        for step, span in zip(run.steps, ordered):
            span_attrs = span.get("attributes") if isinstance(span.get("attributes"), dict) else {}
            raw = dict(step.raw) if isinstance(step.raw, dict) else {}
            for attr, key in (
                ("traceproof_input_schema", "input_schema"),
                ("traceproof_output_schema", "output_schema"),
            ):
                if span_attrs.get(attr):
                    try:
                        raw[key] = json.loads(str(span_attrs[attr]))
                    except json.JSONDecodeError:
                        pass
            steps.append(
                replace(
                    step,
                    raw=raw,
                    kind=str(span_attrs.get("traceproof_original_kind") or step.kind),
                    status=str(span_attrs.get("traceproof_original_status") or ""),
                    source_step=str(span_attrs.get("traceproof_source_step") or step.source_step),
                )
            )
        run = replace(run, steps=tuple(steps), metadata=metadata or run.metadata)
    return run


def judge_via_trajectdb(run: Run, client: TrajectDBClient | None = None) -> dict[str, Any]:
    client = client or TrajectDBClient()
    file_verdict = judge(run, mode="file")
    ingest = client.ingest_run(run)
    spans = client.read_spans_wait(ingest["trace_id"], ingest["spans_sent"])
    if not spans:
        raise RuntimeError("TrajectDB read back returned no spans")
    read_run = spans_to_run(spans, run.run_id)
    db_verdict = judge(read_run, mode="trajectdb")
    match = (
        file_verdict.status == db_verdict.status
        and file_verdict.first_broken_step == db_verdict.first_broken_step
        and file_verdict.failure_class == db_verdict.failure_class
    )
    return {
        "mode": "trajectdb",
        "version": TRAJECTDB_VERSION,
        "trace_id": ingest["trace_id"],
        "spans_sent": ingest["spans_sent"],
        "spans_read": len(spans),
        "readback_verified": len(spans) == ingest["spans_sent"],
        "file_verdict": file_verdict.to_dict(),
        "trajectdb_verdict": db_verdict.to_dict(),
        "verdict_match": match,
    }


def strip_labels(data: dict[str, Any]) -> dict[str, Any]:
    """Copy without ground truth fields, recursively at the top levels."""
    cleaned = {key: value for key, value in data.items() if key not in LABEL_FIELDS}
    if isinstance(cleaned.get("metadata"), dict):
        cleaned["metadata"] = {
            key: value for key, value in cleaned["metadata"].items() if key not in LABEL_FIELDS
        }
    return cleaned


def _history_run(data: dict[str, Any], run_id: str) -> Run | None:
    """Who&When shaped record: history of role and content messages."""
    history = data.get("history") or data.get("execution_trace")
    if not isinstance(history, list) or not history:
        return None
    steps = []
    for index, item in enumerate(history):
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or item.get("name") or item.get("agent") or "agent")
        content = str(item.get("content") or item.get("message") or "")
        steps.append(
            {
                "step": index + 1,
                "source_step": index,
                "kind": "agent",
                "name": role,
                "output": content,
                "status": "ok",
            }
        )
    if not steps:
        return None
    return run_from_data(
        {
            "run_id": run_id,
            "task": str(data.get("question") or data.get("task") or ""),
            "steps": steps,
            "final_answer": steps[-1]["output"],
            "metadata": {"dataset_shape": "history", "synthetic": False},
        }
    )


def _runs_from_file(path: Path, root: Path) -> list[tuple[str, Run]]:
    relative = str(path.relative_to(root))
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("empty file")
    records: list[Any]
    try:
        parsed = json.loads(text)
        records = parsed if isinstance(parsed, list) and parsed and all(
            isinstance(item, dict) and ("history" in item or "steps" in item or "spans" in item)
            for item in parsed
        ) else [parsed]
    except json.JSONDecodeError:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    runs: list[tuple[str, Run]] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        cleaned = strip_labels(record)
        stem = re.sub(r"[^A-Za-z0-9_]+", "_", str(Path(relative).with_suffix(""))).strip("_")
        # Same stem in two source folders must not collide on trace_id:
        # folder load suffixes any duplicate run_id it sees.
        run_id = str(cleaned.get("run_id") or cleaned.get("trace_id") or (f"{stem}_{index + 1}" if len(records) > 1 else stem))
        history_run = _history_run(cleaned, run_id)
        if history_run is not None:
            runs.append((relative, history_run))
        elif any(
            key in cleaned
            for key in ("steps", "spans", "trajectory", "events", "messages", "resourceSpans", "resource_spans", "records", "actions", "turns")
        ):
            cleaned["run_id"] = run_id
            runs.append((relative, run_from_data(cleaned)))
        # Other JSON, such as a labels file, is not a run and is skipped
        # by the caller count, never ingested.
    return runs


def load_folder_runs(folder: str | Path) -> dict[str, Any]:
    """Load every run in a folder. Bad or non run files become rows."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"Folder does not exist: {root}")
    runs: list[tuple[str, Run]] = []
    errors: list[dict[str, str]] = []
    files = sorted(
        path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    seen: dict[str, int] = {}
    for path in files:
        try:
            found = _runs_from_file(path, root)
        except Exception as exc:
            errors.append({"file": str(path.relative_to(root)), "reason": str(exc)[:300]})
            continue
        if not found:
            errors.append({"file": str(path.relative_to(root)), "reason": "no run record in file, skipped"})
            continue
        for relative, run in found:
            if run.run_id in seen:
                seen[run.run_id] += 1
                run = Run(
                    run_id=f"{run.run_id}_{seen[run.run_id]}",
                    task=run.task,
                    steps=run.steps,
                    final_answer=run.final_answer,
                    metadata=run.metadata,
                    source_shape=run.source_shape,
                )
            else:
                seen[run.run_id] = 1
            runs.append((relative, run))
    return {"root": str(root), "files_seen": len(files), "runs": runs, "load_errors": errors}


def _normalised_task(task: str) -> str:
    return re.sub(r"\s+", " ", (task or "").strip().lower())[:300]


def find_diff_pair(
    entries: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Good run versus bad run of the same task, else a labelled fallback.

    Entries carry run, verdict status and trace_id. Same task means the
    normalised task text matches and one verdict is clean and the other
    is failure. The fallback clean versus failure pair is labelled as an
    example pair, never presented as the same task.
    """
    by_task: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        key = _normalised_task(entry["run"].task)
        if key:
            by_task.setdefault(key, []).append(entry)
    for task, group in by_task.items():
        clean = next((e for e in group if e["status"] == "clean"), None)
        bad = next((e for e in group if e["status"] == "failure"), None)
        if clean and bad:
            return {"good": clean, "bad": bad, "basis": "same task, clean verdict versus failure verdict", "task": task}
    clean = next((e for e in entries if e["status"] == "clean"), None)
    bad = next((e for e in entries if e["status"] == "failure"), None)
    if clean and bad:
        return {
            "good": clean,
            "bad": bad,
            "basis": "no same task clean and failure pair in this folder, example clean versus failure pair, not the same task",
            "task": None,
        }
    return None


def _diff_summary(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        return {"row_count": None}
    detail = result.get("detail") if isinstance(result.get("detail"), dict) else {}
    rows = result.get("rows") if isinstance(result.get("rows"), list) else []
    return {
        "row_count": result.get("row_count", len(rows)),
        "first_divergence_step": detail.get("first_divergence_step"),
        "lcs_similarity": detail.get("lcs_similarity"),
        "steps_a": detail.get("steps_a"),
        "steps_b": detail.get("steps_b"),
        "ops": {op: sum(row.get("op") == op for row in rows if isinstance(row, dict)) for op in ("SAME", "CHANGED", "ONLY_A", "ONLY_B")},
        "rows_sample": rows[:6],
    }


def measure_added_value(
    entries: list[dict[str, Any]],
    labels: dict[str, int] | None = None,
    timing: dict[str, float] | None = None,
) -> dict[str, Any]:
    """What candidate selection adds, measured honestly.

    Entries carry run, file verdict status and first broken step.
    Long run accuracy proxy: for long failure runs, does the selected
    investigator window contain the rule verdict step, and when labels
    are supplied separately, the labelled step. Naive overlapping windows
    contain every step by construction, so the honest comparison is
    recall kept at fewer model calls and fewer characters, published
    even when the saving is small or zero.
    """
    selections = [investigator_windows(entry["run"]) for entry in entries]
    long_entries = [
        (entry, selection)
        for entry, selection in zip(entries, selections)
        if len(entry["run"].steps) >= LONG_RUN_STEPS
    ]
    long_failures = [(e, s) for e, s in long_entries if e["status"] == "failure" and e["first_broken_step"]]
    verdict_in_window = sum(
        entry["first_broken_step"] in selection["selected_steps"] for entry, selection in long_failures
    )
    labelled = [
        (entry, selection)
        for entry, selection in long_entries
        if labels and entry["run"].run_id in labels
    ]
    label_in_window = sum(
        labels[entry["run"].run_id] in selection["selected_steps"]  # type: ignore[index]
        for entry, selection in labelled
    )
    return {
        "runs": len(entries),
        "total_steps": sum(len(entry["run"].steps) for entry in entries),
        "long_runs_at_least_25_steps": len(long_entries),
        "long_failure_runs": len(long_failures),
        "long_verdict_step_in_selected_window": verdict_in_window,
        "long_labelled_runs": len(labelled),
        "long_label_step_in_selected_window": label_in_window if labelled else None,
        "naive_model_calls_proxy": sum(s["naive_window_count"] for s in selections),
        "selected_model_calls_proxy": sum(s["selected_model_calls_proxy"] for s in selections),
        "model_calls_saved_proxy": sum(s["model_calls_saved_proxy"] for s in selections),
        "naive_chars_proxy": sum(s["naive_chars"] for s in selections),
        "selected_chars": sum(s["selected_chars"] for s in selections),
        "chars_saved_proxy": sum(s["chars_saved_proxy"] for s in selections),
        "runs_with_candidates": sum(bool(s["candidate_steps"]) for s in selections),
        "candidate_step_total": sum(len(s["candidate_steps"]) for s in selections),
        "timing_seconds": timing or {},
        "note": (
            "Model calls are a one call per window proxy, no model was called. "
            "Window recall is a proxy for long run accuracy, not investigator accuracy."
        ),
    }


def judge_folder_via_trajectdb(
    folder: str | Path,
    client: TrajectDBClient | None = None,
    labels: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Load a whole folder into TrajectDB and measure the round trip."""
    started = time.perf_counter()
    client = client or TrajectDBClient()
    loaded = load_folder_runs(folder)
    entries: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    spans_sent = 0
    spans_read = 0
    ingest_started = time.perf_counter()
    prepared: list[tuple[str, Run, list[dict[str, Any]]]] = []
    for relative, run in loaded["runs"]:
        spans = run_to_spans(run)
        prepared.append((relative, run, spans))
    all_spans = [span for _, _, spans in prepared for span in spans]
    if all_spans:
        spans_sent = client.ingest_spans(all_spans)
    ingest_seconds = time.perf_counter() - ingest_started

    read_started = time.perf_counter()
    file_judge_seconds = 0.0
    for relative, run, spans in prepared:
        trace_id = trace_id_for(run.run_id)
        judge_started = time.perf_counter()
        file_verdict = judge(run, mode="file")
        file_judge_seconds += time.perf_counter() - judge_started
        try:
            read = client.read_spans_wait(trace_id, len(spans))
            read_run = spans_to_run(read, run.run_id)
            db_verdict = judge(read_run, mode="trajectdb")
            match = (
                file_verdict.status == db_verdict.status
                and file_verdict.first_broken_step == db_verdict.first_broken_step
                and file_verdict.failure_class == db_verdict.failure_class
            )
            spans_read += len(read)
            row = {
                "file": relative,
                "run_id": run.run_id,
                "trace_id": trace_id,
                "steps": len(run.steps),
                "spans_sent": len(spans),
                "spans_read": len(read),
                "readback_verified": len(read) == len(spans),
                "status": file_verdict.status,
                "first_broken_step": file_verdict.first_broken_step,
                "failure_class": file_verdict.failure_class,
                "trajectdb_status": db_verdict.status,
                "trajectdb_first_broken_step": db_verdict.first_broken_step,
                "verdict_match": match,
                "suspected_step": file_verdict.suspected_step,
                "atql_query": atql_query(run, file_verdict),
                "atql_rows": [],
                "timeline": [step.to_dict() for step in run.steps],
                "diff": None,
                "judge_visible_note": "ATQL rows and timeline are inspection evidence. TrajectDB does not improve verdicts; file and TrajectDB verdicts match by construction when readback is faithful.",
            }
        except Exception as exc:
            row = {
                "file": relative,
                "run_id": run.run_id,
                "trace_id": trace_id,
                "steps": len(run.steps),
                "spans_sent": len(spans),
                "spans_read": 0,
                "readback_verified": False,
                "status": file_verdict.status,
                "first_broken_step": file_verdict.first_broken_step,
                "failure_class": file_verdict.failure_class,
                "verdict_match": False,
                "error": str(exc)[:500],
            }
        rows.append(row)
        entries.append(
            {
                "run": run,
                "file": relative,
                "trace_id": trace_id,
                "status": file_verdict.status,
                "first_broken_step": file_verdict.first_broken_step,
            }
        )
    read_seconds = time.perf_counter() - read_started

    queries = client.run_candidate_queries()
    query_errors = [
        f"{name}: {result['error']}" for name, result in queries.items() if result.get("error")
    ]

    # Judge visible ATQL: execute each failure query and keep rows for
    # that trace. Query failure is reported per row, never hidden.
    for row, entry in zip(rows, entries):
        if row["status"] != "failure":
            continue
        try:
            found = client.query_rows(row["atql_query"].replace("LIMIT 20", "LIMIT 100000"))
            row["atql_rows"] = [item for item in found if str(item.get("trace_id")) == row["trace_id"]][:20]
            row["atql_row_count_for_trace"] = len(row["atql_rows"])
            row["atql_rows_total_returned"] = len(found)
        except Exception as exc:
            row["atql_error"] = str(exc)[:500]
            query_errors.append(f"atql query {row['run_id']}: {exc}")
        same_task_good = next(
            (
                other for other in entries
                if other is not entry
                and other["status"] == "clean"
                and _normalised_task(other["run"].task) == _normalised_task(entry["run"].task)
                and _normalised_task(entry["run"].task)
            ),
            None,
        )
        if same_task_good:
            try:
                diff_value = client.diff(same_task_good["trace_id"], entry["trace_id"])
                row["diff"] = {
                    "basis": "same task, clean run versus failure run",
                    "good_run_id": same_task_good["run"].run_id,
                    "bad_run_id": entry["run"].run_id,
                    **_diff_summary(diff_value),
                }
            except Exception as exc:
                row["diff_error"] = str(exc)[:500]
                query_errors.append(f"diff query {row['run_id']}: {exc}")

    diff_result = None
    diff_info: dict[str, Any] | None = None
    pair = find_diff_pair(entries)
    if not pair:
        diff_info = {
            "basis": "no good run of the same task and no clean versus failure pair in this folder, DIFF not run",
            "row_count": None,
        }
    if pair:
        try:
            diff_result = client.diff(pair["good"]["trace_id"], pair["bad"]["trace_id"])
            diff_info = {
                "basis": pair["basis"],
                "good_run_id": pair["good"]["run"].run_id,
                "bad_run_id": pair["bad"]["run"].run_id,
                "good_status": pair["good"]["status"],
                "bad_status": pair["bad"]["status"],
                **_diff_summary(diff_result),
            }
        except Exception as exc:
            query_errors.append(f"diff query: {exc}")

    timing = {
        "ingest": round(ingest_seconds, 3),
        "readback_and_db_judge": round(read_seconds, 3),
        "file_judge_only": round(file_judge_seconds, 3),
        "total": round(time.perf_counter() - started, 3),
    }
    added = measure_added_value(entries, labels=labels, timing=timing)
    candidate_result = queries.get("error_then_llm_traces")
    return {
        "mode": "trajectdb",
        "version": TRAJECTDB_VERSION,
        "folder": str(folder),
        "files_seen": loaded["files_seen"],
        "total": len(rows),
        "runs_loaded": len(rows),
        "load_errors": loaded["load_errors"],
        "spans_sent": spans_sent,
        "spans_read": spans_read,
        "readback_verified_runs": sum(bool(row.get("readback_verified")) for row in rows),
        "matched": sum(bool(row.get("verdict_match")) for row in rows),
        "verdict_counts": {
            status: sum(row["status"] == status for row in rows)
            for status in ("clean", "failure", "uncertain")
        },
        "rows": rows,
        "candidate_queries": queries,
        "candidate_query_result": candidate_result,
        "diff": diff_info,
        "diff_result": diff_result,
        "query_errors": query_errors,
        "added_value": added,
        "investigator_selection_sample": [
            investigator_windows(entry["run"])
            for entry in sorted(entries, key=lambda e: -len(e["run"].steps))[:3]
        ],
    }


def _summary(result: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "mode", "version", "folder", "files_seen", "total", "runs_loaded",
        "spans_sent", "spans_read", "readback_verified_runs", "matched",
        "verdict_counts", "query_errors", "added_value", "diff",
    )
    summary = {key: result.get(key) for key in keys}
    summary["load_error_count"] = len(result.get("load_errors") or [])
    summary["judge_visible_failures"] = [
        {
            "run_id": row.get("run_id"),
            "first_broken_step": row.get("first_broken_step"),
            "failure_class": row.get("failure_class"),
            "atql_query": row.get("atql_query"),
            "atql_rows": row.get("atql_rows"),
            "timeline_steps": len(row.get("timeline") or []),
            "diff": row.get("diff"),
        }
        for row in result.get("rows") or []
        if row.get("status") == "failure"
    ][:20]
    summary["trajectdb_verdict_claim"] = "TrajectDB does not improve verdicts. It stores, queries, timelines and diffs recorded runs; verdicts match file mode by construction when readback is faithful."
    summary["candidate_queries"] = {
        name: {k: v for k, v in value.items() if k != "rows_sample"}
        for name, value in (result.get("candidate_queries") or {}).items()
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m traceproof.trajectdb_client")
    parser.add_argument("folder", help="Folder of recorded runs, for example a full dataset folder")
    parser.add_argument("--full", action="store_true", help="Print every row, not only the summary")
    parser.add_argument("--out", help="Write the full result JSON to this path")
    args = parser.parse_args(argv)
    result = judge_folder_via_trajectdb(args.folder)
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps(result if args.full else _summary(result), indent=2, sort_keys=True, default=str))
    ok = (
        result["matched"] == result["total"]
        and result["readback_verified_runs"] == result["total"]
        and not result["query_errors"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
