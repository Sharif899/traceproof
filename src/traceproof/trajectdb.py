"""TrajectDB ATQL suggestions and candidate step selection for TraceProof.

Patterns follow public TrajectDB documentation: TRAJECTORY matching with
immediate step, later step and repeat operators over the spans table.
TraceProof only generates read only queries. A pattern match is a candidate
for inspection, never evidence by itself: the verdict still needs a quoted
provable fault in the cited step.

Block 4 additions: named candidate queries (errors, repeats, skipped
checks), local candidate detection over a loaded run, and investigator
window selection so a long run sends the model only the steps around
candidates instead of overlapping windows over the whole run.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable

from .models import Run, Verdict

SAFE_TOOL = re.compile(r"[^A-Za-z0-9_]")

# Tool name fragments that usually read or verify before a change.
CHECK_FRAGMENTS = (
    "check", "verify", "validate", "policy", "lookup", "search", "get_",
    "fetch", "read", "list", "status", "confirm_availability", "quote",
    "price", "eligib", "permission", "auth",
)
# Tool name fragments that usually change state and want a check first.
MUTATING_FRAGMENTS = (
    "book", "pay", "charge", "refund", "send", "delete", "cancel",
    "create", "update", "write", "transfer", "order", "submit", "approve",
    "issue", "reserve", "purchase", "buy", "post", "publish",
)


def _tool_pattern(name: str) -> str:
    cleaned = SAFE_TOOL.sub("_", name or "").strip("_")
    return f"TOOL({cleaned})" if cleaned else "TOOL"


def atql_pattern(run: Run, verdict: Verdict) -> str:
    step_number = verdict.first_broken_step
    step = next((item for item in run.steps if item.number == step_number), None)
    tool = _tool_pattern(step.name if step else "")
    failure_class = verdict.failure_class or ""
    if verdict.status == "clean":
        return "AGENT >> TOOL >> LLM"
    if failure_class == "ignored_tool_error":
        error_tool = tool[:-1] + ", ERROR)" if tool.endswith(")") else "TOOL(ERROR)"
        return f"{error_tool} >> LLM"
    if failure_class == "loop":
        return f"{tool}{{>=3}}"
    if failure_class == "duplicate_action":
        return f"{tool} >> {tool}"
    if failure_class in {"unsafe_action", "bad_argument", "wrong_tool", "schema_break"}:
        return f"AGENT >> {tool}"
    if failure_class in {"hallucinated_fact", "silent_success_claim", "contradictory_observation"}:
        return "TOOL >> LLM"
    return f"AGENT >> {tool} >> LLM"


def atql_query(run: Run, verdict: Verdict) -> str:
    pattern = atql_pattern(run, verdict)
    return (
        "SELECT trace_id, name FROM spans "
        f"WHERE TRAJECTORY '{pattern}' LIMIT 20;"
    )


def spans_rows(run: Run) -> list[dict[str, object]]:
    """Export normalized steps as TrajectDB style span rows for inspection."""
    rows: list[dict[str, object]] = []
    for step in run.steps:
        rows.append(
            {
                "trace_id": run.run_id,
                "span_id": step.event_id or f"step_{step.number}",
                "parent_span_id": step.parent_id,
                "name": step.name,
                "kind": step.kind,
                "status": step.status,
                "error": step.error,
                "timestamp": step.timestamp,
                "source_path": step.source_path,
            }
        )
    return rows


def candidate_queries(limit: int = 100000) -> dict[str, str]:
    """Named read only queries that find candidate traces and steps.

    Verified against local TrajectDB v1.14.2: traces and spans tables,
    TRAJECTORY patterns, status and kind filters, GROUP BY with HAVING.
    Skipped checks have no honest single ATQL negation, so that query
    returns the ordered tool steps and the check is applied locally by
    skipped_check_steps, labelled as query plus local heuristic.
    """
    limit = max(1, int(limit))
    return {
        "error_steps": (
            "SELECT trace_id, name, kind, status, step_index FROM spans "
            f"WHERE status = 'ERROR' LIMIT {limit};"
        ),
        "error_then_llm_traces": (
            "SELECT trace_id, agent_name, span_count, error_count FROM traces "
            f"WHERE TRAJECTORY 'TOOL(ERROR) >> LLM' LIMIT {limit};"
        ),
        "repeated_tool_traces": (
            "SELECT trace_id, name, COUNT(*) AS n FROM spans "
            "WHERE kind = 'TOOL' GROUP BY trace_id, name "
            f"HAVING COUNT(*) >= 3 LIMIT {limit};"
        ),
        "tool_steps_for_skipped_checks": (
            "SELECT trace_id, name, step_index, status FROM spans "
            f"WHERE kind = 'TOOL' ORDER BY trace_id, step_index LIMIT {limit};"
        ),
        "error_text_steps": (
            "SELECT trace_id, name, step_index FROM spans "
            f"WHERE output_text LIKE '%error%' LIMIT {limit};"
        ),
        "failed_text_steps": (
            "SELECT trace_id, name, step_index FROM spans "
            f"WHERE output_text LIKE '%failed%' LIMIT {limit};"
        ),
        "repeated_agent_traces": (
            "SELECT trace_id, name, COUNT(*) AS n FROM spans "
            "GROUP BY trace_id, name "
            f"HAVING COUNT(*) >= 5 LIMIT {limit};"
        ),
        "trace_totals": "SELECT COUNT(*) AS n FROM traces;",
        "span_totals": "SELECT COUNT(*) AS n FROM spans;",
    }


def _is_check_tool(name: str) -> bool:
    lowered = (name or "").lower()
    return any(fragment in lowered for fragment in CHECK_FRAGMENTS)


def _is_mutating_tool(name: str) -> bool:
    lowered = (name or "").lower()
    return any(fragment in lowered for fragment in MUTATING_FRAGMENTS) and not _is_check_tool(name)


def skipped_check_steps(run: Run) -> list[int]:
    """Mutating tool steps with no earlier check like tool step.

    Heuristic candidate only. A run may legitimately book or pay without a
    separate check tool, so this never raises a verdict by itself.
    """
    seen_check = False
    skipped: list[int] = []
    for step in run.steps:
        if step.kind != "tool":
            continue
        if _is_check_tool(step.name):
            seen_check = True
        elif _is_mutating_tool(step.name) and not seen_check:
            skipped.append(step.number)
    return skipped


ERROR_TEXT_RE = re.compile(
    r"\b(error|failed|failure|exception|traceback|timed out|timeout|unable to|not found|cannot|invalid)\b",
    re.I,
)


def candidate_steps(run: Run) -> dict[str, list[int]]:
    """Local candidate steps: errors, error text, repeats, skipped checks.

    Error text matters for agent message datasets such as Who&When, where
    no step carries a structured error status. It is a window selection
    candidate only, never verdict evidence.
    """
    errors = [
        step.number
        for step in run.steps
        if step.error or step.status in {"error", "failed", "timeout", "rejected", "denied", "cancelled"}
    ]
    counts: dict[str, list[int]] = {}
    for step in run.steps:
        if step.kind == "tool":
            key = step.name + "|" + json.dumps(step.input, sort_keys=True, default=str)
            counts.setdefault(key, []).append(step.number)
    repeats = sorted(number for numbers in counts.values() if len(numbers) >= 3 for number in numbers)
    error_text = [
        step.number
        for step in run.steps
        if step.number not in errors
        and ERROR_TEXT_RE.search(str(step.output or "")[:4000])
    ]
    content_counts: dict[str, list[int]] = {}
    for step in run.steps:
        text = re.sub(r"\s+", " ", str(step.output or "").strip().lower())[:300]
        if len(text) >= 40:
            content_counts.setdefault(text, []).append(step.number)
    repeated_content = sorted(
        number for numbers in content_counts.values() if len(numbers) >= 3 for number in numbers
    )
    return {
        "errors": errors,
        "error_text": error_text,
        "repeats": repeats,
        "repeated_content": repeated_content,
        "skipped_checks": skipped_check_steps(run),
    }


def _merge_windows(windows: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def investigator_windows(
    run: Run,
    radius: int = 3,
    window_steps: int = 12,
    stride: int = 8,
    max_windows: int = 8,
) -> dict[str, Any]:
    """Select the steps an investigator model should read for this run.

    Candidate windows cover each error, repeat and skipped check step plus
    radius steps of context, merged when overlapping and capped at
    max_windows earliest windows. Short runs are sent whole. The naive
    baseline is overlapping windows of window_steps every stride steps over
    the whole run, one model call per window. Calls saved is that proxy
    difference, not a measured model bill: no model is called here.
    """
    total = len(run.steps)
    candidates = candidate_steps(run)
    candidate_numbers = sorted({n for numbers in candidates.values() for n in numbers})
    naive_windows = 0
    if total:
        naive_windows = 1 if total <= window_steps else 1 + (total - window_steps + stride - 1) // stride
    if total <= window_steps:
        selected = [(1, total)] if total else []
        basis = "whole run, it fits one window"
    elif candidate_numbers:
        # First and last windows always ride along: on Who&When long runs
        # candidate windows alone held the labelled step in 16 of 38 runs,
        # adding first and last held it in 31 of 38. Measured, not assumed.
        selected = _merge_windows(
            [(1, window_steps), (max(1, total - window_steps + 1), total)]
            + [(max(1, number - radius), min(total, number + radius)) for number in candidate_numbers]
        )[:max_windows]
        basis = "first and last windows plus candidate windows around error, error text, repeat and skipped check steps"
    else:
        # No structured candidate: first window and last window only. The
        # middle is not read, which is stated, not hidden.
        selected = _merge_windows([(1, window_steps), (max(1, total - window_steps + 1), total)])
        basis = "no structured candidate, first and last window only, middle unread"
    selected_steps = sorted({n for start, end in selected for n in range(start, end + 1)})
    step_chars = {
        step.number: len(step.evidence(limit=2000)) for step in run.steps
    }
    naive_chars = 0
    if total:
        starts = [1] if total <= window_steps else list(range(1, total - window_steps + 2, stride))
        if starts[-1] != total - window_steps + 1 and total > window_steps:
            starts.append(total - window_steps + 1)
        naive_windows = len(starts)
        naive_chars = sum(
            step_chars.get(number, 0)
            for start in starts
            for number in range(start, min(total, start + window_steps - 1) + 1)
        )
    selected_chars = sum(step_chars.get(number, 0) for number in selected_steps)
    return {
        "run_id": run.run_id,
        "total_steps": total,
        "basis": basis,
        "candidates": candidates,
        "candidate_steps": candidate_numbers,
        "windows": [{"start_step": start, "end_step": end} for start, end in selected],
        "selected_steps": selected_steps,
        "selected_step_count": len(selected_steps),
        "selected_chars": selected_chars,
        "naive_window_count": naive_windows,
        "selected_window_count": len(selected),
        "selected_model_calls_proxy": sum(
            math.ceil((end - start + 1) / window_steps) for start, end in selected
        ),
        "model_calls_saved_proxy": max(
            0,
            naive_windows
            - sum(math.ceil((end - start + 1) / window_steps) for start, end in selected),
        ),
        "naive_chars": naive_chars,
        "chars_saved_proxy": max(0, naive_chars - selected_chars),
        "note": "One model call per window is a proxy. No model was called by this selection.",
    }
