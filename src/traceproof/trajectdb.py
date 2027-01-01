"""TrajectDB ATQL suggestions for finding similar recorded runs.

Patterns follow public TrajectDB documentation: TRAJECTORY matching with
immediate step, later step and repeat operators over the spans table.
TraceProof only generates a read only query. It never executes it against a
judge database and never treats the pattern as evidence by itself.
"""

from __future__ import annotations

import re

from .models import Run, Verdict

SAFE_TOOL = re.compile(r"[^A-Za-z0-9_]")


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
