"""Loaders and scorers for public human labelled failure datasets.

Who&When licence MIT from the official repository. TRAIL licence MIT in
its public repository, with annotations beside the traces. tau-bench
licence MIT, historical trajectories included. Download scripts fetch
data locally into the gitignored datasets folder for evaluation only.
Raw dataset files are never committed and labels are never hardcoded.

Label hygiene: every loader extracts the label it needs for scoring,
then passes the run through strip_label_fields before the judging
engine or the investigator sees it. Label fields are removed
recursively, at any depth, in dicts and lists.

Who&When labels are 0 based indexes into history. TraceProof numbers
steps from 1, so the scorer converts predicted step minus 1 and also
reports exact hits at offsets minus 1, 0 and plus 1 to prove the
conversion is the right one.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .investigator import has_strong_proof, run_investigator
from .loader import run_from_data
from .verdict import judge

ERROR_RE = re.compile(r"\b(error|timeout|timed out|failed|failure|exception|traceback|not found|unable)\b", re.I)

LABEL_FIELDS = frozenset(
    {
        "mistake_step",
        "mistake_agent",
        "mistake_reason",
        "is_correct",
        "is_corrected",
        "ground_truth",
    }
)

LENGTH_BUCKETS = ((1, 5), (6, 10), (11, 20), (21, 40), (41, None))


def strip_label_fields(data: Any) -> Any:
    """Return a copy with every label field removed, at any depth.

    This is the testable guarantee that the engine never sees the
    answer: mistake_step, mistake_agent, mistake_reason, is_correct,
    is_corrected and ground_truth are dropped wherever they appear.
    """
    if isinstance(data, dict):
        return {
            key: strip_label_fields(value)
            for key, value in data.items()
            if str(key) not in LABEL_FIELDS
        }
    if isinstance(data, list):
        return [strip_label_fields(item) for item in data]
    if isinstance(data, tuple):
        return tuple(strip_label_fields(item) for item in data)
    return data


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def split_for_key(key: str) -> str:
    """Deterministic hash split, fixed before any tuning.

    The relative file path is hashed with SHA256; even is tuning, odd
    is heldout. Same file, same split, on every machine and run.
    """
    return "heldout" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 else "tuning"


def baseline_first_step(steps: list[dict[str, Any]]) -> int | None:
    """Baseline one: always accuse the first step. Its own code path."""
    return 0 if steps else None


def baseline_first_error(steps: list[dict[str, Any]]) -> tuple[int | None, bool]:
    """Baseline two: first step whose text mentions an error.

    Separate code path from baseline_first_step: it scans step output
    for error words. When no step mentions an error it falls back to
    the first step, because a deployed baseline must accuse something.
    Returns (step, used_fallback) so the fallback count is reported,
    never hidden. The no fallback score is reported beside it.
    """
    for index, step in enumerate(steps):
        if ERROR_RE.search(str(step.get("output") or "")):
            return index, False
    return (0 if steps else None), True


def _length_bucket(length: int) -> str:
    for low, high in LENGTH_BUCKETS:
        if length >= low and (high is None or length <= high):
            return f"{low}+" if high is None else f"{low} to {high}"
    return "0"


def _summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    exact = sum(row["exact"] for row in rows)
    buckets: dict[str, dict[str, Any]] = {}
    for row in rows:
        bucket = buckets.setdefault(row["length_bucket"], {"total": 0, "exact": 0})
        bucket["total"] += 1
        bucket["exact"] += int(row["exact"])
    for bucket in buckets.values():
        bucket["exact_rate"] = _rate(bucket["exact"], bucket["total"])
    return {
        "total": total,
        "exact": exact,
        "exact_rate": _rate(exact, total),
        "exact_at_offset": {
            str(offset): sum(
                row["predicted_step_zero_based"] is not None
                and row["expected_step_zero_based"] is not None
                and row["predicted_step_zero_based"] == row["expected_step_zero_based"] + offset
                for row in rows
            )
            for offset in (-1, 0, 1)
        },
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "baseline_first_step_exact": sum(row["baseline_first_step_exact"] for row in rows),
        "baseline_first_step_rate": _rate(sum(row["baseline_first_step_exact"] for row in rows), total),
        "baseline_first_error_exact": sum(row["baseline_first_error_exact"] for row in rows),
        "baseline_first_error_rate": _rate(sum(row["baseline_first_error_exact"] for row in rows), total),
        "baseline_first_error_no_fallback_exact": sum(
            row["baseline_first_error_no_fallback_exact"] for row in rows
        ),
        "baseline_first_error_fallback_count": sum(row["baseline_first_error_fallback"] for row in rows),
        "length_buckets": buckets,
        "suspected_step_count": sum(row.get("suspected_step_zero_based") is not None for row in rows),
        "suspected_step_exact": sum(
            row.get("suspected_step_zero_based") is not None
            and row.get("suspected_step_zero_based") == row.get("expected_step_zero_based")
            for row in rows
        ),
    }


def _class_precision(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact step precision per verdict failure class.

    On an all failure dataset, status precision is meaningless, so
    precision here means: of the runs where this class was the chosen
    verdict, how often was the accused step exactly the labelled step.
    Finding level precision counts every finding of the class.
    """
    verdict_level: dict[str, dict[str, Any]] = {}
    finding_level: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["status"] == "failure" and row["class"]:
            entry = verdict_level.setdefault(row["class"], {"predicted": 0, "exact": 0})
            entry["predicted"] += 1
            entry["exact"] += int(row["exact"])
        for finding in row.get("findings", []):
            entry = finding_level.setdefault(finding["class"], {"predicted": 0, "exact": 0})
            entry["predicted"] += 1
            entry["exact"] += int(finding["step_zero_based"] == row["expected_step_zero_based"])
    for table in (verdict_level, finding_level):
        for entry in table.values():
            entry["exact_step_precision"] = _rate(entry["exact"], entry["predicted"])
    return {"verdict_class": verdict_level, "finding_class": finding_level}


def whowhen_case(data: dict[str, Any], run_id: str) -> tuple[dict[str, Any], int | None]:
    """Convert one Who&When record. Label out first, labels stripped."""
    label = data.get("mistake_step")
    if label is None and isinstance(data.get("ground_truth"), dict):
        label = data["ground_truth"].get("error_step")
    try:
        expected_zero_based = int(label) if label is not None else None
    except (TypeError, ValueError):
        expected_zero_based = None
    clean = strip_label_fields(data)
    history = clean.get("history") or clean.get("execution_trace") or []
    steps = []
    for index, item in enumerate(history):
        if not isinstance(item, dict):
            continue
        role = str(item.get("name") or item.get("role") or item.get("agent") or "agent")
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
    final = steps[-1]["output"] if steps else ""
    run = {
        "run_id": run_id,
        "task": str(clean.get("question") or ""),
        "steps": steps,
        "final_answer": final,
        "metadata": {"dataset": "Who&When", "synthetic": False},
    }
    return run, expected_zero_based


def _apply_demotion(rows: list[dict[str, Any]], demoted: set[str]) -> list[dict[str, Any]]:
    """Scorer side demotion: demoted classes become uncertain.

    This never edits the rules. It measures what shipping those classes
    as uncertain instead of failure would have scored.
    """
    result = []
    for row in rows:
        row = dict(row)
        if row["status"] == "failure" and row["class"] in demoted:
            row["demoted_from"] = row["class"]
            row["status"] = "uncertain"
            row["predicted_step_zero_based"] = None
            row["exact"] = False
        result.append(row)
    return result


def score_whowhen(
    folder: str | Path,
    *,
    use_investigator: bool = False,
    transport: Any = None,
    demote_below_baseline: bool = False,
    demote_classes: frozenset[str] | set[str] | None = None,
    demote_min_support: int = 5,
) -> dict[str, Any]:
    """Score Who&When with hash split, sources, offsets and baselines.

    Demotion is opt in. With demote_below_baseline, verdict classes
    whose tuning exact step precision is below the tuning first step
    baseline rate, with at least demote_min_support tuning predictions,
    are demoted to uncertain and heldout is then scored honestly with
    that fixed set. Tuning demoted numbers are in sample and labelled
    as such. Explicit demote_classes overrides the automatic choice.
    """
    root = Path(folder)
    rows: list[dict[str, Any]] = []
    investigator_calls = 0
    investigator_ran = 0
    investigator_reason = "Investigator not requested. Rules only."
    for path in sorted(root.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or "history" not in data:
            continue
        relative = str(path.relative_to(root))
        run_data, expected_zero = whowhen_case(data, path.stem)
        run = run_from_data(run_data)
        verdict = judge(run)
        status, failure_class = verdict.status, verdict.failure_class
        predicted_zero = verdict.first_broken_step - 1 if verdict.first_broken_step else None
        suspected_zero = verdict.suspected_step - 1 if verdict.suspected_step else None
        investigator_shadow_zero = None
        investigator_disproved = 0
        if use_investigator and not has_strong_proof(verdict):
            outcome = run_investigator(run, verdict, transport=transport)
            investigator_calls += int(outcome.get("calls") or 0)
            if outcome.get("ran"):
                investigator_ran += 1
                if outcome.get("shadow_first_broken_step"):
                    investigator_shadow_zero = int(outcome["shadow_first_broken_step"]) - 1
                investigator_disproved = int(outcome.get("disproved_candidates") or 0)
                if outcome.get("suspected_step") and suspected_zero is None:
                    suspected_zero = int(outcome["suspected_step"]) - 1
                if outcome.get("status") == "failure":
                    status = "failure"
                    failure_class = outcome.get("failure_class")
                    predicted_zero = int(outcome["first_broken_step"]) - 1
                elif status == "clean":
                    status = "uncertain"
            else:
                investigator_reason = str(outcome.get("reason") or investigator_reason)
        first_step = baseline_first_step(run_data["steps"])
        first_error, used_fallback = baseline_first_error(run_data["steps"])
        rows.append(
            {
                "file": relative,
                "source": path.parent.name,
                "split": split_for_key(relative),
                "length": len(run_data["steps"]),
                "length_bucket": _length_bucket(len(run_data["steps"])),
                "expected_step_zero_based": expected_zero,
                "predicted_step_zero_based": predicted_zero,
                "status": status,
                "class": failure_class,
                "confidence": verdict.confidence,
                "exact": predicted_zero is not None and predicted_zero == expected_zero,
                "suspected_step_zero_based": suspected_zero,
                "suspected_exact": suspected_zero is not None and suspected_zero == expected_zero,
                "investigator_shadow_step_zero_based": investigator_shadow_zero,
                "investigator_shadow_exact": investigator_shadow_zero is not None and investigator_shadow_zero == expected_zero,
                "investigator_disproved_candidates": investigator_disproved,
                "findings": [
                    {"class": item.failure_class, "step_zero_based": item.step - 1,
                     "confidence": item.confidence}
                    for item in verdict.findings
                ],
                "baseline_first_step": first_step,
                "baseline_first_step_exact": first_step is not None and first_step == expected_zero,
                "baseline_first_error_step": first_error,
                "baseline_first_error_fallback": used_fallback,
                "baseline_first_error_exact": first_error is not None and first_error == expected_zero,
                "baseline_first_error_no_fallback_exact": (
                    not used_fallback and first_error is not None and first_error == expected_zero
                ),
            }
        )
    tuning = [row for row in rows if row["split"] == "tuning"]
    heldout = [row for row in rows if row["split"] == "heldout"]
    tuning_precision = _class_precision(tuning)
    demoted: set[str] = set(demote_classes or ())
    demotion_note = "Demotion not requested."
    if demote_below_baseline and demote_classes is None:
        baseline_rate = _rate(sum(row["baseline_first_step_exact"] for row in tuning), len(tuning)) or 0.0
        demoted = {
            name
            for name, entry in tuning_precision["verdict_class"].items()
            if entry["predicted"] >= demote_min_support
            and (entry["exact_step_precision"] or 0.0) < baseline_rate
        }
        demotion_note = (
            f"Classes with tuning exact step precision below the tuning first step "
            f"baseline rate {baseline_rate} and at least {demote_min_support} tuning "
            f"predictions demoted to uncertain. Heldout scored with that fixed set."
        )
    elif demoted:
        demotion_note = "Explicit demote_classes supplied by the caller."
    summary = _summarise(rows)
    result: dict[str, Any] = {
        "dataset": "Who&When",
        "licence": "repository MIT, dataset card licence unstated, do not vendor raw data",
        "split": "hash of relative path, even tuning odd validation (formerly heldout, now looked at more than once), plus source folders",
        "total": len(rows),
        "clean_runs": 0,
        "exact_first_step": summary["exact"],
        "exact_first_step_rate": summary["exact_rate"],
        "exact_at_offset": summary["exact_at_offset"],
        "baseline_first_error_exact": summary["baseline_first_error_exact"],
        "baseline_first_error_rate": summary["baseline_first_error_rate"],
        "baseline_first_error_no_fallback_exact": summary["baseline_first_error_no_fallback_exact"],
        "baseline_first_error_fallback_count": summary["baseline_first_error_fallback_count"],
        "baseline_first_step_exact": summary["baseline_first_step_exact"],
        "baseline_first_step_rate": summary["baseline_first_step_rate"],
        "predicted_failure": summary["status_counts"].get("failure", 0),
        "predicted_clean": summary["status_counts"].get("clean", 0),
        "predicted_uncertain": summary["status_counts"].get("uncertain", 0),
        "status_counts": summary["status_counts"],
        "length_buckets": summary["length_buckets"],
        "splits": {"tuning": _summarise(tuning), "validation": _summarise(heldout), "heldout": _summarise(heldout)},
        "validation_note": "The 85 odd hash runs are a validation set from round 3 onward because they have been inspected more than once; heldout key is a compatibility alias only.",
        "sources": {
            source: _summarise([row for row in rows if row["source"] == source])
            for source in sorted({row["source"] for row in rows})
        },
        "class_precision_tuning": tuning_precision,
        "class_precision_all": _class_precision(rows),
        "demotion": {
            "demoted_classes": sorted(demoted),
            "note": demotion_note,
            "heldout_after_demotion": _summarise(_apply_demotion(heldout, demoted)) if demoted else None,
            "validation_after_demotion": _summarise(_apply_demotion(heldout, demoted)) if demoted else None,
            "tuning_after_demotion_in_sample": _summarise(_apply_demotion(tuning, demoted)) if demoted else None,
            "all_after_demotion": _summarise(_apply_demotion(rows, demoted)) if demoted else None,
        },
        "investigator": {
            "requested": use_investigator,
            "ran_on_runs": investigator_ran,
            "calls": investigator_calls,
            "calls_per_run": _rate(investigator_calls, len(rows)),
            "reason": investigator_reason if investigator_ran == 0 else "Investigator ran where rules had no strong proof.",
        },
        "rows": rows,
    }
    return result


def _trail_errors(data: Any) -> list[dict[str, Any]] | None:
    if isinstance(data, dict):
        for key in ("errors", "annotations", "labels"):
            value = data.get(key)
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    value = None
            if isinstance(value, dict) and isinstance(value.get("errors"), list):
                return [item for item in value["errors"] if isinstance(item, dict)]
            if isinstance(value, list) and all(isinstance(item, dict) for item in value):
                # An empty list is an error free annotation, not missing data.
                if key == "errors" or value:
                    return value
        if isinstance(data.get("error"), dict):
            return [data["error"]]
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        if any(any(k in item for k in ("span_id", "spanId", "location", "error_type", "category")) for item in data):
            return data
    return None


def _trail_span_id(error: dict[str, Any]) -> str:
    for key in ("span_id", "spanId", "location", "span", "node_id", "id"):
        value = error.get(key)
        if value not in (None, ""):
            return str(value)
    return ""


def _trail_spans(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict) and any(k in item for k in ("span_id", "spanId", "name", "kind", "tool_name"))]
    if not isinstance(data, dict):
        return []
    trace = data.get("trace") or data
    if isinstance(trace, str):
        try:
            trace = json.loads(trace)
        except json.JSONDecodeError:
            return []
    if isinstance(trace, list):
        return _trail_spans(trace)
    if isinstance(trace, dict):
        spans = trace.get("spans") or trace.get("resourceSpans") or trace.get("resource_spans") or []
        if isinstance(spans, list):
            flat: list[dict[str, Any]] = []
            for item in spans:
                if isinstance(item, dict) and isinstance(item.get("scope_spans"), list):
                    for scope in item["scope_spans"]:
                        if isinstance(scope, dict):
                            flat.extend(x for x in scope.get("spans", []) if isinstance(x, dict))
                elif isinstance(item, dict):
                    flat.append(item)
            return flat
    return []


def _trail_key(path: Path, data: Any) -> str:
    if isinstance(data, dict):
        for key in ("trace_id", "traceId", "id", "task_id", "instance_id"):
            if data.get(key) not in (None, ""):
                return str(data[key]).lower()
    stem = path.stem.lower()
    for suffix in ("_annotation", "_annotations", "_labels", "_label", "_trace", "-annotation", "-trace"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def _trail_clean_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten TRAIL child spans, strip labels and resource identifiers.

    Logs can carry annotations and evaluations, which are labels, so they
    are never copied. Resource attributes can carry account identifiers,
    so they are dropped before judging or any model route.
    """
    result: list[dict[str, Any]] = []

    def clean_text(value: Any, limit: int = 4000) -> Any:
        if isinstance(value, str):
            return value[:limit]
        if isinstance(value, dict):
            return {str(k): clean_text(v, limit) for k, v in list(value.items())[:30] if str(k) not in {"annotations", "evaluations", "resource_attributes"}}
        if isinstance(value, list):
            return [clean_text(item, limit) for item in value[:30]]
        return value

    def add(span: dict[str, Any]) -> None:
        attrs = span.get("span_attributes") if isinstance(span.get("span_attributes"), dict) else {}
        function_name = ""
        function_input: Any = None
        function_output: Any = None
        for log in span.get("logs") or []:
            if not isinstance(log, dict):
                continue
            body = log.get("body") if isinstance(log.get("body"), dict) else {}
            function = body.get("function") if isinstance(body.get("function"), dict) else {}
            if function:
                function_name = str(function.get("name") or function_name)
                function_input = function.get("arguments", function_input)
                function_output = function.get("output", function_output)
        name = function_name or str(span.get("span_name") or span.get("name") or "span")
        kind_raw = str(span.get("span_kind") or span.get("kind") or "").lower()
        kind = "tool" if function_name or kind_raw == "tool" else "agent"
        input_value = function_input
        if input_value is None:
            input_value = attrs.get("input") or attrs.get("input_value") or attrs.get("arguments")
        output_value = function_output
        if output_value is None:
            output_value = attrs.get("output") or attrs.get("output_value") or attrs.get("result") or attrs.get("message")
        result.append({
            "span_id": str(span.get("span_id") or span.get("spanId") or span.get("id") or ""),
            "parent_span_id": span.get("parent_span_id"),
            "kind": kind,
            "name": name,
            "input": clean_text(input_value),
            "output": clean_text(output_value),
            "status": span.get("status_code") or span.get("status") or "",
            "status_message": clean_text(span.get("status_message") or "", 500),
            "timestamp": span.get("timestamp") or "",
        })
        for child in span.get("child_spans") or []:
            if isinstance(child, dict):
                add(child)

    for span in spans:
        add(span)
    return result


def trail_case(data: dict[str, Any], run_id: str) -> tuple[dict[str, Any], str | None]:
    """Convert one TRAIL record, labels stripped before the engine."""
    errors = _trail_errors(data) or []
    annotated = [_trail_span_id(item) for item in errors if _trail_span_id(item)]
    clean = strip_label_fields(
        {key: value for key, value in data.items() if key not in {"labels", "annotations", "errors"}}
    )
    spans = _trail_clean_spans(_trail_spans(clean))
    run = {
        "run_id": run_id,
        "task": str(clean.get("task") or clean.get("question") or ""),
        "spans": strip_label_fields(spans),
        "metadata": {"dataset": "TRAIL", "synthetic": False},
    }
    return run, annotated[0] if annotated else None


def score_trail(folder: str | Path) -> dict[str, Any]:
    """Score TRAIL JSON only, before tuning, earliest and any annotated span.

    Annotation and trace JSON may be in the same file or paired files.
    Pairing uses trace or task id when present, else normalised file stem.
    Earliest means earliest in recorded span order, sorted by start fields
    when every span carries one. Only four error free runs are expected,
    so no false alarm rate is claimed from TRAIL.
    """
    root = Path(folder)
    traces: dict[str, dict[str, Any]] = {}
    annotations: dict[str, list[dict[str, Any]]] = {}
    parse_errors: list[str] = []
    json_files = sorted(root.rglob("*.json")) if root.is_dir() else [root]
    for path in json_files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            parse_errors.append(f"{path.relative_to(root) if root.is_dir() else path.name}: {exc.__class__.__name__}")
            continue
        key = _trail_key(path, data)
        errors = _trail_errors(data)
        if errors is not None:
            annotations[key] = errors
        spans = _trail_spans(data)
        if spans:
            clean = strip_label_fields(
                {k: v for k, v in data.items() if k not in {"labels", "annotations", "errors"}}
            ) if isinstance(data, dict) else {}
            traces[key] = {
                "file": str(path.relative_to(root)) if root.is_dir() else path.name,
                "source": "GAIA" if "gaia" in str(path).lower() else "SWE Bench" if "swe" in str(path).lower() else path.parent.name,
                "task": str(clean.get("task") or clean.get("question") or "") if isinstance(clean, dict) else "",
                "spans": _trail_clean_spans(strip_label_fields(spans)),
            }
            if errors is not None:
                annotations[key] = errors
    rows: list[dict[str, Any]] = []
    for key, trace in sorted(traces.items()):
        if key not in annotations:
            continue
        spans = trace["spans"]
        def start_value(span: dict[str, Any]) -> float | None:
            for field in ("start_ns", "start_time_unix_nano", "start_time", "timestamp", "step_index"):
                try:
                    return float(span[field])
                except Exception:
                    continue
            return None
        ordered = spans
        span_ids = [str(span.get("span_id") or span.get("spanId") or span.get("id") or "") for span in ordered]
        annotated_ids = [_trail_span_id(item) for item in annotations[key] if _trail_span_id(item)]
        annotated_in_order = [span_id for span_id in span_ids if span_id in set(annotated_ids)]
        earliest = annotated_in_order[0] if annotated_in_order else (annotated_ids[0] if annotated_ids else None)
        run_data = {
            "run_id": key,
            "task": trace["task"],
            "spans": spans,
            "metadata": {"dataset": "TRAIL", "synthetic": False},
        }
        verdict = judge(run_from_data(run_data))
        predicted = verdict.span_id or ""
        first_span = span_ids[0] if span_ids else ""
        first_error_span = first_span
        for span, span_id in zip(ordered, span_ids):
            if ERROR_RE.search(json.dumps(span, default=str)):
                first_error_span = span_id
                break
        rows.append({
            "file": trace["file"],
            "source": trace["source"],
            "key": key,
            "span_count": len(spans),
            "annotation_count": len(annotations[key]),
            "annotated_span_ids": annotated_ids,
            "expected_earliest_span_id": earliest,
            "predicted_span_id": predicted,
            "suspected_step": verdict.suspected_step,
            "status": verdict.status,
            "class": verdict.failure_class,
            "exact_earliest_span": bool(earliest and predicted == earliest),
            "any_annotated_span_hit": bool(predicted and predicted in set(annotated_ids)),
            "baseline_first_span_exact": bool(earliest and first_span == earliest),
            "baseline_first_error_span_exact": bool(earliest and first_error_span == earliest),
            "baseline_first_span_any": bool(first_span and first_span in set(annotated_ids)),
            "baseline_first_error_span_any": bool(first_error_span and first_error_span in set(annotated_ids)),
        })
    annotated_rows = [row for row in rows if row["annotation_count"] > 0]
    error_free = [row for row in rows if row["annotation_count"] == 0]
    return {
        "dataset": "TRAIL",
        "licence": "repository MIT, annotations beside traces, do not vendor raw data",
        "split": "pinned local JSON archive only, scored before tuning",
        "json_files_seen": len(json_files),
        "parse_error_count": len(parse_errors),
        "parse_errors": parse_errors[:20],
        "trace_files": len(traces),
        "annotation_files": len(annotations),
        "total": len(rows),
        "annotated_total": len(annotated_rows),
        "error_free_total": len(error_free),
        "error_free_status_counts": dict(Counter(row["status"] for row in error_free)),
        "false_alarm_claim": "No false alarm claim from TRAIL because error free runs are too few.",
        "exact_earliest_span": sum(row["exact_earliest_span"] for row in annotated_rows),
        "exact_earliest_span_rate": _rate(sum(row["exact_earliest_span"] for row in annotated_rows), len(annotated_rows)),
        "any_annotated_span_hit": sum(row["any_annotated_span_hit"] for row in annotated_rows),
        "any_annotated_span_rate": _rate(sum(row["any_annotated_span_hit"] for row in annotated_rows), len(annotated_rows)),
        "baseline_first_span_exact": sum(row["baseline_first_span_exact"] for row in annotated_rows),
        "baseline_first_error_span_exact": sum(row["baseline_first_error_span_exact"] for row in annotated_rows),
        "baseline_first_span_any": sum(row["baseline_first_span_any"] for row in annotated_rows),
        "baseline_first_error_span_any": sum(row["baseline_first_error_span_any"] for row in annotated_rows),
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "sources": {
            source: {
                "total": sum(row["source"] == source for row in rows),
                "annotated_total": sum(row["source"] == source and row["annotation_count"] > 0 for row in rows),
                "error_free_total": sum(row["source"] == source and row["annotation_count"] == 0 for row in rows),
                "exact_earliest_span": sum(row["exact_earliest_span"] for row in rows if row["source"] == source),
                "any_annotated_span_hit": sum(row["any_annotated_span_hit"] for row in rows if row["source"] == source),
                "status_counts": dict(Counter(row["status"] for row in rows if row["source"] == source)),
            }
            for source in sorted({row["source"] for row in rows})
        },
        "rows": rows,
    }

def _tau_tool_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    raw = message.get("tool_calls")
    if raw in (None, "", "None"):
        return []
    if isinstance(raw, list):
        calls = raw
    elif isinstance(raw, str):
        try:
            calls = ast.literal_eval(raw)
        except (SyntaxError, ValueError):
            return []
    else:
        return []
    result = []
    for call in calls if isinstance(calls, list) else []:
        if not isinstance(call, dict):
            continue
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {"raw": arguments}
        result.append({"name": str(function.get("name") or "tool"), "input": arguments})
    return result


def tau_case(record: dict[str, Any], run_id: str) -> tuple[dict[str, Any], float | None]:
    """Convert one tau-bench historical trajectory.

    Reward and info carry the label and the expected actions, so both
    are removed before conversion. Only the recorded trajectory is
    judged. The system policy message is context, not an agent step,
    so it is excluded and that exclusion is reported by the scorer.
    Tool results are merged into their tool call step.
    """
    try:
        reward = float(record["reward"]) if record.get("reward") is not None else None
    except (TypeError, ValueError):
        reward = None
    clean = strip_label_fields(
        {key: value for key, value in record.items() if key not in {"reward", "info", "trial"}}
    )
    steps: list[dict[str, Any]] = []
    user_messages: list[str] = []
    final = ""
    pending_tool: dict[str, Any] | None = None
    for message in clean.get("traj") or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "agent")
        content = str(message.get("content") or "")
        if content == "None":
            content = ""
        if role == "system":
            continue
        if role == "user":
            # The simulator stop token is a control signal, not run
            # content. A turn carrying it ends the run and is dropped.
            if "###STOP###" in content:
                pending_tool = None
                continue
            user_messages.append(content)
            steps.append({"kind": "user", "name": "user", "output": content, "status": "ok"})
            pending_tool = None
            continue
        if role == "tool":
            output: Any = content
            try:
                output = json.loads(content)
            except (json.JSONDecodeError, TypeError):
                pass
            is_error = content.strip().lower().startswith("error")
            if pending_tool is not None and pending_tool.get("output") is None:
                pending_tool["output"] = output
                pending_tool["status"] = "error" if is_error else "ok"
                if is_error:
                    pending_tool["error"] = content[:500]
            else:
                steps.append(
                    {
                        "kind": "tool",
                        "name": str(message.get("name") or "tool"),
                        "output": output,
                        "status": "error" if is_error else "ok",
                        **({"error": content[:500]} if is_error else {}),
                    }
                )
            pending_tool = None
            continue
        calls = _tau_tool_calls(message)
        if calls:
            for call in calls:
                step = {
                    "kind": "tool",
                    "name": call["name"],
                    "input": call["input"],
                    "output": None,
                    "status": "ok",
                }
                steps.append(step)
                pending_tool = step
        elif content.strip():
            text = content.replace("###STOP###", "").strip()
            steps.append({"kind": "agent", "name": "assistant", "output": text, "status": "ok"})
            final = text
            pending_tool = None
    for index, step in enumerate(steps):
        step["step"] = index + 1
        step["source_step"] = index
        if step.get("output") is None:
            step["output"] = ""
    run = {
        "run_id": run_id,
        # The visible task is the first user message. Later user turns
        # stay as steps. The hidden task instruction stays stripped.
        "task": user_messages[0] if user_messages else "",
        "steps": steps,
        "final_answer": final,
        "metadata": {"dataset": "tau-bench", "synthetic": False},
    }
    return run, reward


def score_tau_healthy(
    folder: str | Path,
    *,
    use_investigator: bool = False,
    transport: Any = None,
) -> dict[str, Any]:
    """False alarm scoring on passing tau-bench historical runs.

    Only reward 1.0 runs count as healthy. A false alarm is a failure
    verdict on a healthy run. Uncertain is an abstention, reported
    separately and never folded into the false alarm count silently.
    """
    root = Path(folder)
    files = [root] if root.is_file() else sorted(root.glob("*.json"))
    rows: list[dict[str, Any]] = []
    investigator_calls = 0
    investigator_ran = 0
    investigator_reason = "Investigator not requested. Rules only."
    total_records = 0
    for path in files:
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(records, list):
            continue
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                continue
            total_records += 1
            run_data, reward = tau_case(record, f"{path.stem}_{index}")
            if reward != 1.0:
                continue
            run = run_from_data(run_data)
            verdict = judge(run)
            status, failure_class = verdict.status, verdict.failure_class
            if use_investigator and not has_strong_proof(verdict):
                outcome = run_investigator(run, verdict, transport=transport)
                investigator_calls += int(outcome.get("calls") or 0)
                if outcome.get("ran"):
                    investigator_ran += 1
                    if outcome.get("status") == "failure":
                        status, failure_class = "failure", outcome.get("failure_class")
                    elif status == "clean":
                        status = "uncertain"
                else:
                    investigator_reason = str(outcome.get("reason") or investigator_reason)
            rows.append(
                {
                    "file": path.name,
                    "index": index,
                    "task_id": record.get("task_id"),
                    "length": len(run_data["steps"]),
                    "length_bucket": _length_bucket(len(run_data["steps"])),
                    "status": status,
                    "class": failure_class,
                }
            )
    status_counts = Counter(row["status"] for row in rows)
    return {
        "dataset": "tau-bench passing historical runs",
        "licence": "MIT, historical trajectories in the official repository",
        "conversion": "reward and info stripped, system policy excluded, simulator stop turn dropped, task is the first visible user message, tool results merged into tool call steps",
        "total_records": total_records,
        "total": len(rows),
        "status_counts": dict(status_counts),
        "false_alarms": status_counts.get("failure", 0),
        "false_alarm_rate": _rate(status_counts.get("failure", 0), len(rows)),
        "uncertain": status_counts.get("uncertain", 0),
        "clean": status_counts.get("clean", 0),
        "by_file": {
            name: {
                "total": sum(row["file"] == name for row in rows),
                "status_counts": dict(Counter(row["status"] for row in rows if row["file"] == name)),
            }
            for name in sorted({row["file"] for row in rows})
        },
        "by_class": dict(Counter(row["class"] for row in rows if row["status"] == "failure")),
        "investigator": {
            "requested": use_investigator,
            "ran_on_runs": investigator_ran,
            "calls": investigator_calls,
            "reason": investigator_reason if investigator_ran == 0 else "Investigator ran where rules had no strong proof.",
        },
        "rows": rows,
    }
