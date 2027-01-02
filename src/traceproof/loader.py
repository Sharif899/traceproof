"""Load recorded agent runs from TrajectDB and common trace export shapes.

The loader is deliberately tolerant at the boundary and strict in the model:
many export shapes enter, one chronological Step tuple leaves. Synthetic
fixtures stay labelled synthetic in their own metadata. Official participant
samples can be added as fixtures without changing checks.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import Run, Step

STEP_KEYS = (
    "steps",
    "trajectory",
    "spans",
    "events",
    "trace",
    "records",
    "actions",
    "messages",
    "turns",
    "observations",
    "nodes",
    "rows",
)
MAX_FILE_BYTES = 20_000_000
MAX_STEPS = 50_000
FALSE_ERROR_VALUES = {"", "false", "0", "none", "null", "no error", "ok", "success", "successful"}


def _snake(key: str) -> str:
    key = key.strip()
    key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key)
    return key.replace("-", "_").replace(".", "_").lower()


def _normalise_keys(value: Any, depth: int = 0) -> Any:
    if depth > 30:
        raise ValueError("Run data is nested too deeply")
    if isinstance(value, dict):
        return {_snake(str(key)): _normalise_keys(item, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalise_keys(item, depth + 1) for item in value]
    return value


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
    if isinstance(value, (int, float, bool)):
        return str(value)
    return json.dumps(value, sort_keys=True, default=str)


def _parse_json_value(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            try:
                return _normalise_keys(json.loads(stripped))
            except (json.JSONDecodeError, RecursionError):
                return value
    return value


def _attributes(raw: dict[str, Any]) -> dict[str, Any]:
    attrs = raw.get("attributes")
    if isinstance(attrs, dict):
        return attrs
    if isinstance(attrs, list):
        result: dict[str, Any] = {}
        for item in attrs:
            if not isinstance(item, dict):
                continue
            key = item.get("key") or item.get("name")
            value = item.get("value")
            if isinstance(value, dict):
                value = _first(
                    value,
                    ("string_value", "int_value", "double_value", "bool_value", "array_value", "kvlist_value"),
                    value,
                )
                if isinstance(value, dict) and "values" in value:
                    value = value["values"]
            if key:
                result[_snake(str(key))] = value
        return result
    return {}


def _error_text(value: Any) -> str:
    if value in (None, False, 0, "", [], {}):
        return ""
    if isinstance(value, dict):
        nested = _first(value, ("message", "error_message", "detail", "code", "type"), "")
        text = _as_text(nested)
    else:
        text = _as_text(value)
    return "" if text.strip().lower() in FALSE_ERROR_VALUES else text.strip()


def _status_text(value: Any, error: str, output: Any) -> str:
    if isinstance(value, dict):
        value = _first(value, ("code", "status", "name", "message"), "")
    status = _as_text(value).strip().lower().replace("-", "_").replace(" ", "_")
    status_map = {
        "2": "error",
        "status_code_error": "error",
        "err": "error",
        "failed": "error",
        "failure": "error",
        "exception": "error",
        "timed_out": "timeout",
        "timeout": "timeout",
        "rejected": "error",
        "declined": "error",
        "refused": "error",
        "unsuccessful": "error",
        "aborted": "error",
        "not_completed": "error",
        "denied": "error",
        "cancelled": "error",
        "canceled": "error",
        "1": "ok",
        "status_code_ok": "ok",
        "success": "ok",
        "successful": "ok",
        "completed": "ok",
        "complete": "ok",
        "done": "ok",
    }
    if status.isdigit() and int(status) >= 400:
        status = "error"
    status = status_map.get(status, status)
    if isinstance(output, dict):
        if output.get("success") is False or output.get("ok") is False:
            status = "error"
        if output.get("completed") is False or output.get("approved") is False:
            status = "error"
        for key in ("status", "state", "outcome", "result_status"):
            raw = output.get(key)
            if isinstance(raw, str) and raw.strip().lower().replace(" ", "_") in {
                "failed", "failure", "declined", "rejected", "denied",
                "refused", "unsuccessful", "aborted", "not_completed", "error",
            }:
                status = "error"
        keys = {str(key).lower() for key in output}
        if keys and keys <= {"message", "detail", "details", "reason", "description", "code"}:
            text = " ".join(str(item) for item in output.values() if isinstance(item, str)).lower()
            if any(word in text for word in (
                "declined", "rejected", "denied", "refused", "unsuccessful",
                "did not complete", "could not be completed", "not completed",
                "unable to complete", "request failed", "payment failed",
            )):
                status = "error"
        nested_error = _error_text(output.get("error"))
        if nested_error:
            status = "error"
    if error and status in {"", "ok"}:
        status = "error"
    return status


def _kind_name(merged: dict[str, Any]) -> tuple[str, str]:
    role = str(_first(merged, ("role",), "")).lower()
    kind = str(
        _first(
            merged,
            ("kind", "type", "span_kind", "event_type", "node_type", "gen_ai_operation_name"),
            role or "step",
        )
    ).lower().replace("-", "_").replace(" ", "_")
    name = str(
        _first(
            merged,
            (
                "tool",
                "tool_name",
                "gen_ai_tool_name",
                "function_name",
                "name",
                "action",
                "operation",
                "span_name",
                "event_name",
            ),
            "",
        )
    )
    function = merged.get("function")
    if isinstance(function, dict):
        name = str(function.get("name") or name)
        kind = "tool"
    elif isinstance(function, str) and not name:
        name = function
    if any(key in merged for key in ("tool", "tool_name", "gen_ai_tool_name", "tool_calls", "function_call")):
        kind = "tool"
    if kind in {"function", "function_call", "tool_call", "action", "tool_result"}:
        kind = "tool"
    if role == "tool":
        kind = "tool"
    if role in {"assistant", "system", "user"} and kind in {"step", role}:
        kind = role
    if not name:
        name = kind
    return kind, name


def _step_from(raw: Any, source_path: str) -> Step:
    if not isinstance(raw, dict):
        return Step(
            number=0,
            kind="malformed",
            name=type(raw).__name__,
            output=raw,
            raw={"value": raw},
            source_path=source_path,
        )
    attrs = _attributes(raw)
    merged = {**attrs, **raw}
    # Semantic convention attributes often carry the real tool payload.
    aliases = {
        "gen_ai_tool_call_arguments": "input",
        "gen_ai_tool_call_result": "output",
        "tool_arguments": "input",
        "tool_result": "output",
        "tool_args": "input",
        "input_text": "input",
        "output_text": "output",
        "input_value": "input",
        "output_value": "output",
    }
    for source, target in aliases.items():
        if source in merged and target not in merged:
            merged[target] = merged[source]
    kind, name = _kind_name(merged)
    function = merged.get("function") if isinstance(merged.get("function"), dict) else {}
    function_call = merged.get("function_call") if isinstance(merged.get("function_call"), dict) else {}
    input_value = _first(
        merged,
        ("input", "inputs", "arguments", "args", "parameters", "params", "request", "tool_input", "payload"),
    )
    if input_value is None:
        input_value = function.get("arguments") or function_call.get("arguments")
    input_value = _parse_json_value(input_value)
    output_value = _first(
        merged,
        ("output", "outputs", "result", "response", "observation", "tool_output", "content", "return_value", "text", "message", "body"),
    )
    output_value = _parse_json_value(output_value)
    error = _error_text(_first(merged, ("error", "error_message", "exception", "failure", "error_type"), ""))
    if not error and str(merged.get("status", "")).upper() == "ERROR":
        error = _error_text(merged.get("status_message")) or "status ERROR"
    if not error and isinstance(output_value, dict):
        error = _error_text(output_value.get("error"))
    status = _status_text(_first(merged, ("status", "state", "outcome", "status_code"), ""), error, output_value)
    timestamp = _as_text(
        _first(
            merged,
            ("timestamp", "start_time", "started_at", "time", "start_time_unix_nano", "start_ns", "created_at"),
            "",
        )
    )
    source_step = _as_text(_first(merged, ("step", "step_number", "step_index", "index", "sequence", "sequence_number"), ""))
    event_id = _as_text(
        _first(merged, ("event_id", "span_id", "id", "tool_call_id", "call_id", "node_id"), "")
    )
    parent_id = _as_text(_first(merged, ("parent_id", "parent_span_id", "parent_event_id"), ""))
    return Step(
        number=0,
        kind=kind,
        name=name,
        input=input_value,
        output=output_value,
        status=status,
        error=error,
        timestamp=timestamp,
        raw=raw,
        event_id=event_id,
        parent_id=parent_id,
        source_step=source_step,
        source_path=source_path,
    )


def _flatten_steps(raw_steps: list[Any], base_path: str) -> list[Step]:
    steps: list[Step] = []

    def add(raw: Any, path: str) -> None:
        if len(steps) >= MAX_STEPS:
            raise ValueError(f"Run has more than {MAX_STEPS} steps")
        if isinstance(raw, dict) and isinstance(raw.get("tool_calls"), list) and raw["tool_calls"]:
            content = raw.get("content")
            if content:
                steps.append(_step_from({**raw, "tool_calls": []}, path))
            for index, call in enumerate(raw["tool_calls"]):
                if isinstance(call, dict):
                    function = call.get("function") if isinstance(call.get("function"), dict) else {}
                    call_raw = {
                        "kind": "tool",
                        "tool": function.get("name") or call.get("name") or "tool",
                        "input": function.get("arguments") or call.get("arguments") or call.get("input"),
                        "event_id": call.get("id") or call.get("tool_call_id") or "",
                        "status": call.get("status", ""),
                        "error": call.get("error", ""),
                        "output": call.get("output") or call.get("result"),
                        "timestamp": raw.get("timestamp", ""),
                        "step": raw.get("step", ""),
                    }
                    steps.append(_step_from(call_raw, f"{path}.tool_calls[{index}]"))
                else:
                    steps.append(_step_from(call, f"{path}.tool_calls[{index}]"))
        else:
            steps.append(_step_from(raw, path))
        if isinstance(raw, dict):
            for key in ("children", "child_spans", "substeps"):
                children = raw.get(key)
                if isinstance(children, list):
                    for index, child in enumerate(children):
                        add(child, f"{path}.{key}[{index}]")

    for index, raw in enumerate(raw_steps):
        add(raw, f"{base_path}[{index}]")
    return _merge_tool_results(steps)


def _merge_tool_results(steps: list[Step]) -> list[Step]:
    """Merge OpenAI style tool result messages into their tool call step."""
    by_id: dict[str, int] = {}
    for index, step in enumerate(steps):
        if step.event_id and step.event_id not in by_id:
            by_id[step.event_id] = index
    merged: list[Step] = []
    consumed: set[int] = set()
    for index, step in enumerate(steps):
        raw = step.raw
        role = str(raw.get("role", "")).lower() if isinstance(raw, dict) else ""
        call_id = _as_text(raw.get("tool_call_id") or raw.get("call_id") or "") if isinstance(raw, dict) else ""
        if role == "tool" and call_id in by_id and by_id[call_id] != index:
            target_index = by_id[call_id]
            target = steps[target_index]
            replacement = Step(
                number=target.number,
                kind=target.kind,
                name=target.name,
                input=target.input,
                output=step.output if step.output not in (None, "") else target.output,
                status=step.status or target.status,
                error=step.error or target.error,
                timestamp=target.timestamp or step.timestamp,
                raw={**target.raw, "tool_result": step.raw},
                event_id=target.event_id,
                parent_id=target.parent_id,
                source_step=target.source_step,
                source_path=target.source_path,
            )
            steps[target_index] = replacement
            consumed.add(index)
    for index, step in enumerate(steps):
        if index not in consumed:
            merged.append(step)
    return merged


def _timestamp_key(step: Step) -> float | None:
    text = step.timestamp.strip()
    if not text:
        return None
    try:
        number = float(text)
        # OpenTelemetry nanoseconds and milliseconds both sort correctly
        # relative to each other within one export.
        return number
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except ValueError:
        return None


NUMBERING_CHOICES = ("exclude_task", "include_task", "zero_based")


def _order_and_number(steps: list[Step], start: int = 1) -> tuple[Step, ...]:
    keys = [_timestamp_key(step) for step in steps]
    if steps and all(key is not None for key in keys) and keys != sorted(keys):
        ordered = [step for _, step in sorted(zip(keys, steps), key=lambda pair: pair[0])]
    else:
        ordered = steps
    numbered: list[Step] = []
    for index, step in enumerate(ordered, start=start):
        numbered.append(
            Step(
                number=index,
                kind=step.kind,
                name=step.name,
                input=step.input,
                output=step.output,
                status=step.status,
                error=step.error,
                timestamp=step.timestamp,
                raw=step.raw,
                event_id=step.event_id,
                parent_id=step.parent_id,
                source_step=step.source_step,
                source_path=step.source_path,
            )
        )
    return tuple(numbered)


def _unwrap(data: Any) -> tuple[Any, str]:
    shape = "json"
    current = data
    for _ in range(5):
        if not isinstance(current, dict):
            break
        if any(isinstance(current.get(key), list) for key in STEP_KEYS):
            break
        nested = None
        for key in ("data", "run", "trajectory_record", "result_record", "record"):
            if isinstance(current.get(key), (dict, list)):
                nested = current[key]
                shape = key
                break
        if nested is None:
            break
        # Preserve outer metadata beside the nested run.
        if isinstance(nested, dict):
            merged = {**current, **nested}
            for key in ("data", "run", "trajectory_record", "result_record", "record"):
                merged.pop(key, None)
            current = merged
        else:
            current = nested
    return current, shape


def _otel_steps(data: dict[str, Any]) -> list[Any] | None:
    resource_spans = data.get("resource_spans")
    if not isinstance(resource_spans, list):
        return None
    spans: list[Any] = []
    for resource in resource_spans:
        if not isinstance(resource, dict):
            continue
        for scope in resource.get("scope_spans", []) or []:
            if isinstance(scope, dict) and isinstance(scope.get("spans"), list):
                spans.extend(scope["spans"])
        if isinstance(resource.get("spans"), list):
            spans.extend(resource["spans"])
    return spans


def run_from_data(data: Any, source_shape: str = "json", numbering: str = "exclude_task") -> Run:
    """Numbering convention is explicit, never silent.

    Leading system messages are context, not agent steps, in every
    convention, so they never offset numbering. Default exclude_task:
    the opening task message is also context and the first recorded
    agent step after it is step 1, matching the organiser guidance
    that precise step matching starts at 1. include_task counts the
    opening task message as step 1. zero_based excludes the opening
    task message and numbers the first recorded agent step as step 0.
    A system message later in the run keeps its number, because it
    arrived during the run and can be evidence.
    """
    if numbering not in NUMBERING_CHOICES:
        raise ValueError(f"numbering must be one of {NUMBERING_CHOICES}")
    try:
        data = _normalise_keys(data)
    except RecursionError as exc:
        raise ValueError("Run data is nested too deeply") from exc
    data, unwrap_shape = _unwrap(data)
    container: dict[str, Any] = {}
    raw_steps: list[Any] | None = None
    shape = source_shape if unwrap_shape == "json" else unwrap_shape
    base_path = "$"
    if isinstance(data, list):
        raw_steps = data
        shape = "list"
    elif isinstance(data, dict):
        container = data
        otel = _otel_steps(data)
        if otel is not None:
            raw_steps = otel
            shape = "resource_spans"
            base_path = "$.resource_spans"
        else:
            for key in STEP_KEYS:
                value = data.get(key)
                if isinstance(value, list):
                    raw_steps = value
                    shape = key
                    base_path = f"$.{key}"
                    break
                if isinstance(value, dict) and value and all(isinstance(item, dict) for item in value.values()):
                    raw_steps = list(value.values())
                    shape = key
                    base_path = f"$.{key}"
                    break
        if raw_steps is None:
            raw_steps = [data]
            shape = "single"
    else:
        raise ValueError("Run data must be a JSON object, JSON array, or JSON lines file")

    flat_steps = _flatten_steps(raw_steps, base_path)
    # Header and root span records carry task metadata, not display steps.
    flat_steps = [step for step in flat_steps if not (step.kind in {"header", "root"} or step.name.lower() in {"run_header", "agent_run", "root_span"})]
    # Leading system messages set up the agent. They are not agent
    # steps and must not push the first agent step past step 1.
    leading_system = 0
    while leading_system < len(flat_steps) and flat_steps[leading_system].kind == "system":
        leading_system += 1
    if leading_system:
        flat_steps = flat_steps[leading_system:]
    steps = _order_and_number(flat_steps)

    metadata: dict[str, Any] = {}
    if isinstance(container.get("metadata"), dict):
        metadata.update(container["metadata"])
    for key in (
        "expected_state",
        "final_state",
        "required_steps",
        "required_tools",
        "allowed_tools",
        "policy_evidence_required",
        "expected_tools",
        "required_outcomes",
        "complete",
        "truncated",
        "synthetic",
    ):
        if key in container:
            metadata[key] = container[key]

    task = _as_text(_first(container, ("task", "instruction", "prompt", "goal", "user_request", "query"), ""))
    if not task and isinstance(container.get("metadata"), dict):
        task = _as_text(_first(container["metadata"], ("task", "instruction", "prompt", "goal", "user_request", "query"), ""))
    if not task:
        for raw_step in raw_steps:
            if isinstance(raw_step, dict):
                attrs = _attributes(raw_step)
                task = _as_text(_first(attrs, ("task", "instruction", "prompt", "goal", "user_request", "query"), ""))
                if not task and isinstance(raw_step.get("events"), list):
                    for event in raw_step["events"]:
                        if isinstance(event, dict):
                            event_attrs = _attributes(event)
                            if "task" in str(event.get("name", "")).lower() or "user" in str(event.get("name", "")).lower():
                                task = _as_text(_first(event_attrs, ("text", "task", "prompt", "message"), ""))
                                if task:
                                    break
                if task:
                    break
    if not task:
        for step in steps:
            if step.kind == "user" and step.output:
                task = _as_text(step.output)
                break
            if step.kind == "agent" and step.input:
                task = _as_text(step.input)
                break
    final_answer = _as_text(
        _first(container, ("final_answer", "final", "answer", "final_result", "final_response", "response", "completion", "output_text"), "")
    )
    if not final_answer and isinstance(container.get("metadata"), dict):
        final_answer = _as_text(_first(container["metadata"], ("final_answer", "final", "answer", "final_result", "final_response", "response"), ""))
    if not final_answer and isinstance(container.get("result"), (str, int, float)):
        final_answer = _as_text(container["result"])
    if not final_answer:
        for step in reversed(steps):
            if step.kind in {"assistant", "final", "llm", "agent"} and step.output not in (None, "", {}, []):
                # A tool planning note is not a final answer. Assistant and
                # final kinds are; llm and agent only when named final like.
                if step.kind in {"assistant", "final"} or step is steps[-1] or any(
                    word in step.name.lower() for word in ("final", "answer", "response", "complete")
                ):
                    final_answer = _as_text(step.output)
                    break
    # Numbering convention: leading system messages were already
    # excluded above. Default exclude_task also treats the initial
    # user task event as context, not a numbered trajectory step, so
    # the first agent step is step 1.
    # Later user turns keep their numbers. include_task and zero_based
    # are explicit caller choices documented in run_from_data.
    if numbering in {"exclude_task", "zero_based"} and steps and task and steps[0].kind == "user" and _as_text(steps[0].output).strip() == task.strip():
        steps = _order_and_number(list(steps[1:]), start=0 if numbering == "zero_based" else 1)
    elif numbering == "zero_based":
        steps = _order_and_number(list(steps), start=0)
    metadata["numbering"] = numbering
    metadata["leading_system_messages_excluded"] = leading_system
    return Run(
        run_id=str(_first(container, ("run_id", "trace_id", "id", "trajectory_id"), "run")),
        task=task,
        steps=steps,
        final_answer=final_answer,
        metadata=metadata,
        source_shape=shape,
    )


def load_run(path: str | Path, numbering: str = "exclude_task") -> Run:
    file_path = Path(path)
    if file_path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"Run file is larger than {MAX_FILE_BYTES} bytes: {file_path}")
    text = file_path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError(f"Run file is empty: {file_path}")
    try:
        return run_from_data(json.loads(text), source_shape=file_path.suffix.lstrip(".") or "json", numbering=numbering)
    except RecursionError as exc:
        raise ValueError("Run data is nested too deeply") from exc
    except json.JSONDecodeError:
        rows = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} of {file_path}") from exc
            except RecursionError as exc:
                raise ValueError("Run data is nested too deeply") from exc
        if not rows:
            raise ValueError(f"Run file is empty: {file_path}")
        first = _normalise_keys(rows[0]) if isinstance(rows[0], dict) else {}
        if isinstance(first, dict) and any(isinstance(first.get(key), list) for key in STEP_KEYS):
            if len(rows) > 1:
                raise ValueError("JSON lines file contains multiple runs. Use batch mode for multiple runs.")
            return run_from_data(rows[0], source_shape="jsonl", numbering=numbering)
        header_keys = {"run_id", "trace_id", "task", "instruction", "final_answer", "metadata", "goal"}
        if isinstance(first, dict) and header_keys.intersection(first) and not (
            {"tool", "tool_name", "kind", "role", "name"} & set(first)
        ):
            container = dict(rows[0])
            container["steps"] = rows[1:]
            return run_from_data(container, source_shape="jsonl", numbering=numbering)
        run = run_from_data(rows, source_shape="jsonl", numbering=numbering)
        return Run(
            run_id=run.run_id,
            task=run.task,
            steps=run.steps,
            final_answer=run.final_answer,
            metadata=run.metadata,
            source_shape="jsonl",
        )
