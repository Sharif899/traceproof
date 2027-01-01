"""Load recorded agent runs from common TrajectDB and trace export shapes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Run, Step


STEP_KEYS = ("steps", "trajectory", "spans", "events", "trace", "records", "actions")


def _first(data: dict[str, Any], keys: tuple[str, ...], default: Any = None) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return default


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str)


def _step_from(raw: Any, number: int) -> Step:
    if not isinstance(raw, dict):
        return Step(number=number, kind="malformed", name=type(raw).__name__, output=raw, raw={"value": raw})
    attrs = raw.get("attributes") if isinstance(raw.get("attributes"), dict) else {}
    merged = {**attrs, **raw}
    kind = str(_first(merged, ("kind", "type", "span_kind", "event_type", "role"), "step")).lower()
    name = str(
        _first(
            merged,
            ("tool", "tool_name", "name", "action", "function", "operation", "span_name"),
            kind,
        )
    )
    if "tool" in merged or "tool_name" in merged:
        kind = "tool"
    input_value = _first(
        merged,
        ("input", "inputs", "arguments", "args", "parameters", "params", "request", "tool_input"),
    )
    output_value = _first(
        merged,
        ("output", "outputs", "result", "response", "observation", "tool_output", "content"),
    )
    status = str(_first(merged, ("status", "state", "outcome"), "")).lower()
    error = _as_text(_first(merged, ("error", "error_message", "exception", "failure"), ""))
    if error and not status:
        status = "error"
    timestamp = _as_text(_first(merged, ("timestamp", "start_time", "started_at", "time"), ""))
    return Step(
        number=int(_first(merged, ("step", "step_number", "index", "sequence"), number) or number),
        kind=kind,
        name=name,
        input=input_value,
        output=output_value,
        status=status,
        error=error,
        timestamp=timestamp,
        raw=raw,
    )


def run_from_data(data: Any, source_shape: str = "json") -> Run:
    if isinstance(data, list):
        raw_steps = data
        container: dict[str, Any] = {}
        shape = "list"
    elif isinstance(data, dict):
        container = data
        raw_steps = None
        shape = source_shape
        for key in STEP_KEYS:
            if isinstance(data.get(key), list):
                raw_steps = data[key]
                shape = key
                break
        if raw_steps is None:
            # A single span or step object is still a valid one step run.
            raw_steps = [data]
            shape = "single"
    else:
        raise ValueError("Run data must be a JSON object, JSON array, or JSON lines file")
    steps = tuple(_step_from(raw, index + 1) for index, raw in enumerate(raw_steps))
    metadata = {}
    for key in (
        "expected_state",
        "final_state",
        "required_steps",
        "required_tools",
        "allowed_tools",
        "policy_evidence_required",
        "expected_tools",
    ):
        if key in container:
            metadata[key] = container[key]
    if isinstance(container.get("metadata"), dict):
        metadata.update(container["metadata"])
    return Run(
        run_id=str(_first(container, ("run_id", "trace_id", "id", "trajectory_id"), "run")),
        task=_as_text(_first(container, ("task", "instruction", "prompt", "goal"), "")),
        steps=steps,
        final_answer=_as_text(
            _first(container, ("final_answer", "final", "answer", "result", "final_result"), "")
        ),
        metadata=metadata,
        source_shape=shape,
    )


def load_run(path: str | Path) -> Run:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Run file is empty: {file_path}")
    try:
        return run_from_data(json.loads(text), source_shape=file_path.suffix.lstrip(".") or "json")
    except json.JSONDecodeError:
        rows = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} of {file_path}") from exc
        if rows and all(isinstance(row, dict) and any(key in row for key in STEP_KEYS) for row in rows[:1]):
            return run_from_data(rows[0], source_shape="jsonl")
        run = run_from_data(rows, source_shape="jsonl")
        return Run(
            run_id=run.run_id,
            task=run.task,
            steps=run.steps,
            final_answer=run.final_answer,
            metadata=run.metadata,
            source_shape="jsonl",
        )
