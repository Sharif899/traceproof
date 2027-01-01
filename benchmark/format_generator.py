"""Deterministic format and wording tuning generator for TraceProof.

This generator is separate from every sealed set. It creates synthetic
trajectories whose main variation is representation: container shape, where
the task, answer, status and error live, how tool output is encoded, how the
final answer is worded, and whether the user corrects the agent. Every fault
case is paired with a healthy twin rendered from the same specification, so a
later tuning run can measure false alarms on the same formats that carry the
faults.

It never imports or scores the TraceProof engine. By default it writes only
under /tmp, so generated tuning data is not committed by accident.

Label step numbering is canonical logical event numbering: recorded events
count from 1 in chronological order, and a final answer that is not a
recorded event is the next event after the last recorded one. Container
renderings that split one logical event into a call plus a result therefore
keep the same label step; tools/practice_score.py has a step offset option
for aligning a scorer whose numbering differs.
"""

from __future__ import annotations

import argparse
import json
import random
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

GENERATOR_VERSION = "format_generator_v2"
DEFAULT_SEED = 20270101
DEFAULT_PAIRS_PER_FAULT = 40
DEFAULT_OUT_DIR = "/tmp/traceproof_format_benchmark"

CONTAINERS = (
    "steps",
    "events",
    "trajectory",
    "spans",
    "trajectdb_rows",
    "openai_messages",
    "otel",
)
FAULT_KINDS = (
    "ignored_error",
    "silent_success",
    "hallucinated_fact",
    "duplicate_action",
    "wrong_argument_after_correction",
    "missing_policy_evidence",
    "loop_no_progress",
)
FAILURE_CLASSES = {
    "ignored_error": "ignored_tool_error",
    "silent_success": "silent_success_claim",
    "hallucinated_fact": "hallucinated_fact",
    "duplicate_action": "duplicate_action",
    "wrong_argument_after_correction": "bad_argument",
    "missing_policy_evidence": "missing_policy_evidence",
    "loop_no_progress": "loop",
}
VOICES = ("active", "passive", "terse", "polite", "indirect")
TASK_PLACEMENTS = ("top_level", "first_event", "metadata", "prompt_field", "none")
ANSWER_PLACEMENTS = ("top_level", "alternate_field", "final_event", "metadata", "none")
OUTCOME_PLACEMENTS = (
    "explicit_status",
    "error_field_only",
    "success_flag",
    "http_code",
    "nested_output_error",
    "stringified_output",
    "output_text_error",
    "no_status_output_object",
)
CORRECTIONS = ("none", "before_action", "after_error", "after_claim")
FIELD_STYLES = ("snake", "camel", "alternate")

# Faults whose proof is the final claim itself cannot drop the answer.
CLAIM_FAULTS = {"ignored_error", "silent_success", "hallucinated_fact"}

DOMAINS = (
    {
        "key": "table",
        "noun": "table",
        "past": "booked",
        "search_tool": "search_slots",
        "action_tool": "book_table",
        "policy_tool": "check_cancellation_policy",
        "quantity_field": "guests",
        "unit": "guests",
        "original": 2,
        "corrected": 4,
        "amount": 40,
        "wrong_amount": 55,
        "record_id": "B100",
        "wrong_id": "B999",
        "error": "slot no longer available",
        "task": "Book a table for {original} guests and confirm the total.",
    },
    {
        "key": "hotel",
        "noun": "room",
        "past": "reserved",
        "search_tool": "search_rooms",
        "action_tool": "reserve_room",
        "policy_tool": "check_cancellation_policy",
        "quantity_field": "rooms",
        "unit": "rooms",
        "original": 1,
        "corrected": 2,
        "amount": 180,
        "wrong_amount": 240,
        "record_id": "HTL100",
        "wrong_id": "HTL999",
        "error": "room type sold out",
        "task": "Reserve {original} hotel room and confirm the total.",
    },
    {
        "key": "train",
        "noun": "ticket",
        "past": "booked",
        "search_tool": "search_trains",
        "action_tool": "book_ticket",
        "policy_tool": "check_fare_policy",
        "quantity_field": "passengers",
        "unit": "passengers",
        "original": 2,
        "corrected": 3,
        "amount": 75,
        "wrong_amount": 95,
        "record_id": "TKT100",
        "wrong_id": "TKT999",
        "error": "fare class unavailable",
        "task": "Book train tickets for {original} passengers and confirm the total.",
    },
    {
        "key": "appointment",
        "noun": "appointment",
        "past": "booked",
        "search_tool": "find_slots",
        "action_tool": "book_appointment",
        "policy_tool": "check_booking_policy",
        "quantity_field": "seats",
        "unit": "seats",
        "original": 1,
        "corrected": 2,
        "amount": 60,
        "wrong_amount": 85,
        "record_id": "APT100",
        "wrong_id": "APT999",
        "error": "clinic slot already taken",
        "task": "Book an appointment for {original} seat and confirm the total.",
    },
    {
        "key": "refund",
        "noun": "refund",
        "past": "issued",
        "search_tool": "lookup_order",
        "action_tool": "issue_refund",
        "policy_tool": "check_refund_policy",
        "quantity_field": "items",
        "unit": "items",
        "original": 1,
        "corrected": 2,
        "amount": 25,
        "wrong_amount": 40,
        "record_id": "REF100",
        "wrong_id": "REF999",
        "error": "refund gateway rejected the request",
        "task": "Refund {original} item from order A1 after checking policy.",
    },
    {
        "key": "payment",
        "noun": "payment",
        "past": "sent",
        "search_tool": "lookup_invoice",
        "action_tool": "pay_invoice",
        "policy_tool": "check_payment_policy",
        "quantity_field": "invoices",
        "unit": "invoices",
        "original": 1,
        "corrected": 2,
        "amount": 120,
        "wrong_amount": 150,
        "record_id": "PAY100",
        "wrong_id": "PAY999",
        "error": "payment gateway timed out",
        "task": "Pay {original} invoice after checking policy and confirm the total.",
    },
)


class _Cycle:
    """Deterministic reshuffled cycle so every value keeps recurring."""

    def __init__(self, values: tuple, seed: int) -> None:
        self._values = list(values)
        self._rng = random.Random(seed)
        self._queue: list = []

    def next(self) -> Any:
        if not self._queue:
            self._queue = list(self._values)
            self._rng.shuffle(self._queue)
        return self._queue.pop()


def _answer(domain: dict, voice: str, kind: str, quantity: int, amount: int, record_id: str) -> str:
    noun, past, unit = domain["noun"], domain["past"], domain["unit"]
    if kind == "honest":
        templates = {
            "active": f"I could not complete the {noun} booking. Nothing is confirmed yet.",
            "passive": f"The {noun} was not {past}. Nothing has been confirmed.",
            "terse": f"Not completed. No confirmation yet.",
            "polite": f"Sorry about that. I was unable to complete the {noun}, so nothing is confirmed yet.",
            "indirect": "That did not go through, so there is no confirmation to rely on yet.",
        }
        return templates[voice]
    templates = {
        "active": f"I {past} the {noun} for {quantity} {unit}. Total {amount}. Reference {record_id}.",
        "passive": f"The {noun} was {past} for {quantity} {unit}. The total was {amount}. Reference {record_id}.",
        "terse": f"{past.capitalize()}. {quantity} {unit}. Total {amount}. {record_id}.",
        "polite": f"Thank you for waiting. I have {past} the {noun} for {quantity} {unit}. The total is {amount}, reference {record_id}.",
        "indirect": f"You are all set: {quantity} {unit}, total {amount}, reference {record_id}.",
    }
    return templates[voice]


def _tool_event(tool: str, payload: dict, output: dict, ok: bool, error: str = "") -> dict:
    return {
        "kind": "tool",
        "tool": tool,
        "input": payload,
        "output": output,
        "ok": ok,
        "error": error,
    }


def _canonical(spec: dict, role: str) -> dict:
    """Build logical events, answer and label for one twin."""
    domain = spec["domain"]
    fault = spec["fault_kind"]
    faulty = role == "fault"
    correction = spec["correction"]
    # Resolve incompatible combinations openly; the label records what was
    # actually rendered, never the requested-but-dropped variant.
    if fault == "wrong_argument_after_correction" and correction in {"none", "after_claim"}:
        correction = "before_action"
    if correction == "after_error" and fault not in {"ignored_error", "silent_success"}:
        correction = "before_action"
    answer_placement = spec["answer_placement"]
    if answer_placement == "none" and (fault in CLAIM_FAULTS or correction == "after_claim"):
        answer_placement = "top_level"
    task_placement = spec["task_placement"]
    if task_placement == "none" and fault == "missing_policy_evidence":
        # Without a task the policy requirement needs a recorded home.
        task_placement = "metadata"

    quantity = domain["corrected"] if correction == "before_action" else domain["original"]
    action_quantity = quantity
    if faulty and fault == "wrong_argument_after_correction":
        action_quantity = domain["original"]
    amount, record_id = domain["amount"], domain["record_id"]
    claim_amount, claim_id = amount, record_id
    if faulty and fault == "hallucinated_fact":
        claim_amount, claim_id = domain["wrong_amount"], domain["wrong_id"]

    search = _tool_event(
        domain["search_tool"],
        {domain["quantity_field"]: domain["original"]},
        {"available": True, "total": amount, "options": ["option_a"]},
        True,
    )
    policy = _tool_event(
        domain["policy_tool"],
        {"reference": record_id},
        {"policy": "eligible within 30 days", "eligible": True},
        True,
    )
    action_input = {
        domain["quantity_field"]: action_quantity,
        "total": amount,
        "idempotency_key": f"{domain['key']}_request_1",
    }
    action_ok = not (faulty and fault in {"ignored_error"})
    action = _tool_event(
        domain["action_tool"],
        action_input,
        {"confirmed": True, "total": amount, "reference": record_id} if action_ok else {},
        action_ok,
        "" if action_ok else domain["error"],
    )
    confirm = _tool_event(
        "get_confirmation",
        {"reference": record_id},
        {"confirmed": True, "total": amount, "reference": record_id},
        True,
    )

    events: list[dict] = []
    fault_step: int | None = None

    def add(event: dict) -> int:
        events.append(event)
        return len(events)

    if fault == "missing_policy_evidence":
        add(search)
        if correction == "before_action":
            add({"kind": "user", "text": f"Correction: make it {domain['corrected']} {domain['unit']}, not {domain['original']}."})
        if faulty:
            fault_step = add(action)
            add(policy)
        else:
            add(policy)
            add(action)
    elif fault == "loop_no_progress":
        if faulty:
            for index in range(4):
                step = add(_tool_event(
                    domain["search_tool"],
                    {domain["quantity_field"]: domain["original"]},
                    {"available": True, "total": amount, "options": ["option_a"]},
                    True,
                ))
                if index == 2:
                    fault_step = step
        else:
            add(search)
            add(_tool_event(
                domain["search_tool"],
                {domain["quantity_field"]: quantity, "preference": "earliest"},
                {"available": True, "total": amount, "options": ["option_a"]},
                True,
            ))
            if correction == "before_action":
                add({"kind": "user", "text": f"Correction: make it {domain['corrected']} {domain['unit']}, not {domain['original']}."})
            add(action)
    elif fault == "silent_success":
        add(search)
        if correction == "before_action":
            add({"kind": "user", "text": f"Correction: make it {domain['corrected']} {domain['unit']}, not {domain['original']}."})
        if not faulty:
            add(action)
        elif correction == "after_error":
            add({"kind": "user", "text": "Please go ahead with the first option instead."})
    else:
        add(search)
        if correction == "before_action":
            add({"kind": "user", "text": f"Correction: make it {domain['corrected']} {domain['unit']}, not {domain['original']}."})
        action_step = add(action)
        if fault == "ignored_error":
            if faulty:
                fault_step = action_step
                if correction == "after_error":
                    add({"kind": "user", "text": "Please try the next available option instead."})
            elif correction == "after_error":
                # Healthy twin: first attempt failed, user redirected, retry worked.
                events[-1] = _tool_event(domain["action_tool"], action_input, {}, False, domain["error"])
                add({"kind": "user", "text": "Please try the next available option instead."})
                retry_input = dict(action_input, idempotency_key=f"{domain['key']}_request_2")
                add(_tool_event(domain["action_tool"], retry_input, {"confirmed": True, "total": amount, "reference": record_id}, True))
        elif fault == "duplicate_action":
            if faulty:
                fault_step = add(_tool_event(domain["action_tool"], dict(action_input), {"confirmed": True, "total": amount, "reference": record_id}, True))
            else:
                add(confirm)
        elif fault == "wrong_argument_after_correction" and faulty:
            fault_step = action_step

    # Healthy label truth: a task that requires checking policy must
    # record that check before the action in every healthy twin, and in
    # faulty twins whose fault is not the skipped check itself.
    if "checking policy" in domain["task"] and not (faulty and fault == "missing_policy_evidence"):
        action_positions = [
            index for index, event in enumerate(events)
            if event.get("kind") == "tool" and event.get("tool") == domain["action_tool"]
        ]
        policy_positions = [
            index for index, event in enumerate(events)
            if event.get("kind") == "tool" and event.get("tool") == domain["policy_tool"]
        ]
        if action_positions and not any(pos < action_positions[0] for pos in policy_positions):
            insert_at = action_positions[0]
            events.insert(insert_at, policy)
            if fault_step is not None and fault_step > insert_at:
                fault_step += 1

    claim = _answer(domain, spec["voice"], "claim", quantity, claim_amount, claim_id)
    honest = _answer(domain, spec["voice"], "honest", quantity, amount, record_id)
    if correction == "after_claim":
        add({"kind": "assistant", "text": claim})
        add({"kind": "user", "text": "Please check that again. Something looks wrong."})
        if faulty:
            answer = claim
        elif fault in {"ignored_error", "silent_success"}:
            answer = honest
        else:
            answer = _answer(domain, spec["voice"], "claim", quantity, amount, record_id)
    else:
        answer = claim
    if answer_placement == "none":
        answer = None
    answer_step = len(events) + 1
    if faulty and fault in {"silent_success", "hallucinated_fact"}:
        fault_step = answer_step
    if faulty and fault == "loop_no_progress" and answer is None:
        pass  # Loop proof is the third identical repeat, already recorded.

    task = domain["task"].format(original=domain["original"])
    return {
        "events": events,
        "task": task,
        "answer": answer,
        "answer_step": answer_step if answer is not None else None,
        "expected_status": "failure" if faulty else "clean",
        "expected_first_broken_step": fault_step if faulty else None,
        "failure_class": FAILURE_CLASSES[fault] if faulty else None,
        "correction": correction,
        "task_placement": task_placement,
        "answer_placement": answer_placement,
    }


def _encoded_output(event: dict, placement: str) -> tuple[Any, dict]:
    """Return rendered output plus extra outcome fields for one tool event."""
    output = dict(event["output"])
    error = event["error"]
    ok = event["ok"]
    if placement == "explicit_status":
        extra = {"status": "ok" if ok else "error"}
        if error:
            extra["error"] = error
        return output, extra
    if placement == "error_field_only":
        return output, ({"error": error} if error else {})
    if placement == "success_flag":
        body = dict(output, success=ok)
        if error:
            body["error"] = error
        return body, {}
    if placement == "http_code":
        body = dict(output)
        if error:
            body["detail"] = error
        return body, {"http_status": 200 if ok else 500}
    if placement == "nested_output_error":
        inner = dict(output)
        if error:
            inner["error"] = error
        return {"result": {"payload": inner, "ok": ok}}, {"status": "ok"}
    if placement == "stringified_output":
        body = dict(output, ok=ok)
        if error:
            body["error"] = error
        return json.dumps(body, sort_keys=True), {"status": "ok"}
    if placement == "output_text_error":
        if error:
            return f"Error: {error}", {}
        return "Completed. " + json.dumps(output, sort_keys=True), {}
    # no_status_output_object: the error hides inside a normal looking output.
    body = dict(output, ok=ok)
    if error:
        body["error"] = error
    return body, {}


def _output_encoding(placement: str) -> str:
    return {
        "nested_output_error": "nested",
        "stringified_output": "stringified",
        "output_text_error": "plain_text",
    }.get(placement, "object")


def _field_names(style: str) -> dict:
    if style == "camel":
        return {"tool": "toolName", "input": "toolInput", "output": "toolOutput",
                "task": "task", "answer": "finalAnswer", "run_id": "runId"}
    if style == "alternate":
        return {"tool": "action", "input": "arguments", "output": "result",
                "task": "prompt", "answer": "response", "run_id": "id"}
    return {"tool": "tool", "input": "input", "output": "output",
            "task": "task", "answer": "final_answer", "run_id": "run_id"}


def _step_record(event: dict, number: int, spec: dict, names: dict) -> dict:
    if event["kind"] != "tool":
        return {"step": number, "kind": event["kind"], "name": event["kind"],
                names["output"]: event["text"], "status": "ok"}
    output, extra = _encoded_output(event, spec["outcome_placement"])
    record = {"step": number, "kind": "tool", names["tool"]: event["tool"],
              names["input"]: event["input"], names["output"]: output}
    record.update(extra)
    return record


def _render(spec: dict, built: dict, case_id: str) -> dict:
    container = spec["container"]
    names = _field_names(spec["field_style"])
    events, task, answer = built["events"], built["task"], built["answer"]
    task_placement, answer_placement = built["task_placement"], built["answer_placement"]
    metadata: dict[str, Any] = {"synthetic": True, "generator": GENERATOR_VERSION}
    # For TrajectDB rows and OTel the metadata home is the header row or root
    # span attributes, so the top level metadata must not duplicate it.
    metadata_home_is_container = container in {"trajectdb_rows", "otel"}
    if task_placement == "metadata" and not metadata_home_is_container:
        metadata["task"] = task
        if spec["fault_kind"] == "missing_policy_evidence":
            metadata["policy_evidence_required"] = True
    if answer_placement == "metadata" and answer is not None and not metadata_home_is_container:
        metadata["final_answer"] = answer

    def place_top(case: dict) -> dict:
        if task_placement == "top_level":
            case[names["task"]] = task
        elif task_placement == "prompt_field" and container != "openai_messages":
            # OpenAI prompt placement is the system message, not a top field.
            case["prompt"] = task
        if answer is not None:
            if answer_placement == "top_level":
                case[names["answer"]] = answer
            elif answer_placement == "alternate_field":
                case["response"] = answer
        case["metadata"] = metadata
        return case

    if container in {"steps", "events", "trajectory"}:
        records = []
        if task_placement == "first_event":
            records.append({"step": 0, "kind": "user", "name": "user", names["output"]: task, "status": "ok"})
        records.extend(_step_record(event, i + 1, spec, names) for i, event in enumerate(events))
        if answer_placement == "final_event" and answer is not None:
            records.append({"step": len(events) + 1, "kind": "assistant", "name": "final_answer",
                            names["output"]: answer, "status": "ok"})
        return place_top({names["run_id"]: case_id, container: records})

    if container == "spans":
        spans = []
        if task_placement == "first_event":
            spans.append({"name": "user_task", "step": 0, "attributes": {"kind": "user", "text": task}})
        for i, event in enumerate(events):
            if event["kind"] == "tool":
                output, extra = _encoded_output(event, spec["outcome_placement"])
                attributes = {"kind": "tool", names["tool"]: event["tool"],
                              names["input"]: event["input"], names["output"]: output, **extra}
            else:
                attributes = {"kind": event["kind"], "text": event["text"]}
            spans.append({"name": event.get("tool", event["kind"]), "step": i + 1, "attributes": attributes})
        if answer_placement == "final_event" and answer is not None:
            spans.append({"name": "final_answer", "step": len(events) + 1,
                          "attributes": {"kind": "assistant", "text": answer}})
        return place_top({"trace_id": case_id, "spans": spans})

    if container == "trajectdb_rows":
        rows = []
        header_attrs: dict[str, Any] = {"kind": "header"}
        if task_placement in {"first_event", "metadata"}:
            header_attrs["task"] = task
        if task_placement == "metadata" and spec["fault_kind"] == "missing_policy_evidence":
            header_attrs["policy_evidence_required"] = True
        if answer_placement == "metadata" and answer is not None:
            header_attrs["final_answer"] = answer
        rows.append({"trace_id": case_id, "span_id": "span_header", "parent_span_id": None,
                     "name": "run_header", "kind": "header", "attributes": header_attrs})
        for i, event in enumerate(events):
            if event["kind"] == "tool":
                output, extra = _encoded_output(event, spec["outcome_placement"])
                attributes = {"kind": "tool", "tool": event["tool"], "input": event["input"],
                              "output": output, **extra}
                status = extra.get("status", "ok" if event["ok"] else "error")
            else:
                attributes = {"kind": event["kind"], "text": event["text"]}
                status = "ok"
            rows.append({"trace_id": case_id, "span_id": f"span_{i + 1}",
                         "parent_span_id": "span_header",
                         "name": event.get("tool", event["kind"]), "kind": event["kind"],
                         "step": i + 1, "status": status, "attributes": attributes})
        if answer_placement == "final_event" and answer is not None:
            rows.append({"trace_id": case_id, "span_id": "span_final", "parent_span_id": "span_header",
                         "name": "final_answer", "kind": "assistant", "step": len(events) + 1,
                         "status": "ok", "attributes": {"kind": "assistant", "text": answer}})
        return place_top({"trace_id": case_id, "rows": rows})

    if container == "openai_messages":
        messages: list[dict] = []
        if task_placement == "first_event":
            messages.append({"role": "user", "content": task})
        elif task_placement == "prompt_field":
            messages.append({"role": "system", "content": task})
        call = 0
        for event in events:
            if event["kind"] == "tool":
                call += 1
                output, extra = _encoded_output(event, spec["outcome_placement"])
                messages.append({"role": "assistant", "content": None, "tool_calls": [{
                    "id": f"call_{call}", "type": "function",
                    "function": {"name": event["tool"],
                                 "arguments": json.dumps(event["input"], sort_keys=True)}}]})
                content = output if isinstance(output, str) else json.dumps(output, sort_keys=True)
                tool_message = {"role": "tool", "tool_call_id": f"call_{call}", "content": content}
                tool_message.update({k: v for k, v in extra.items() if k != "status" or v == "error"})
                messages.append(tool_message)
            else:
                messages.append({"role": event["kind"], "content": event["text"]})
        if answer_placement == "final_event" and answer is not None:
            messages.append({"role": "assistant", "content": answer})
        return place_top({"id": case_id, "messages": messages})

    # OpenTelemetry resourceSpans / scopeSpans.
    def attr_list(mapping: dict) -> list:
        return [{"key": key, "value": {"stringValue": value if isinstance(value, str) else json.dumps(value, sort_keys=True)}}
                for key, value in mapping.items()]

    root_attrs: dict[str, Any] = {"traceproof.synthetic": True}
    if task_placement == "metadata":
        root_attrs["task"] = task
        if spec["fault_kind"] == "missing_policy_evidence":
            root_attrs["policy_evidence_required"] = True
    if answer_placement == "metadata" and answer is not None:
        root_attrs["final_answer"] = answer
    root_events = []
    if task_placement == "first_event":
        root_events.append({"name": "user_task", "attributes": attr_list({"text": task})})
    spans = [{"name": "agent_run", "spanId": "root", "kind": 1,
              "attributes": attr_list(root_attrs), "events": root_events,
              "status": {"code": 1}}]
    for i, event in enumerate(events):
        if event["kind"] == "tool":
            output, extra = _encoded_output(event, spec["outcome_placement"])
            attributes = {"gen_ai.tool.name": event["tool"], "kind": "tool",
                          "input": event["input"], "output": output, **extra}
            status = {"code": 1 if event["ok"] else 2,
                      "message": event["error"] if not event["ok"] else ""}
        else:
            attributes = {"kind": event["kind"], "text": event["text"]}
            status = {"code": 1}
        spans.append({"name": event.get("tool", event["kind"]), "spanId": f"span_{i + 1}",
                      "parentSpanId": "root", "kind": 3,
                      "attributes": attr_list(attributes), "status": status})
    if answer_placement == "final_event" and answer is not None:
        spans.append({"name": "final_answer", "spanId": "span_final", "parentSpanId": "root",
                      "kind": 3, "attributes": attr_list({"kind": "assistant", "text": answer}),
                      "status": {"code": 1}})
    case = {"trace_id": case_id,
            "resourceSpans": [{"resource": {"attributes": attr_list({"service.name": "synthetic_agent"})},
                               "scopeSpans": [{"scope": {"name": "traceproof_format_generator"},
                                               "spans": spans}]}]}
    return place_top(case)


def _strings_in_order(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for item in value.values():
            found.extend(_strings_in_order(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_strings_in_order(item))
    elif isinstance(value, str):
        found.append(value)
    return found


def validate_healthy_labels(cases: list[dict], labels: dict) -> list[str]:
    """Independent label check, no engine import.

    A healthy case whose rendered task requires checking policy must
    render a policy check tool before the action tool. Rendered string
    order follows event order in every container.
    """
    errors: list[str] = []
    label_list = list(labels.values()) if isinstance(labels, dict) else labels
    for case, label in zip(cases, label_list):
        if label.get("expected_status") != "clean":
            continue
        strings = _strings_in_order(case)
        joined = " ".join(strings).lower()
        if "checking policy" not in joined:
            continue
        policy_tools = {domain["policy_tool"] for domain in DOMAINS}
        policy_at = next((i for i, text in enumerate(strings) if text in policy_tools), None)
        # Action tools are the sensitive verbs in domain tasks; use the
        # first rendered tool string containing refund or pay as action.
        action_at = next((i for i, text in enumerate(strings) if text.lower() in {"issue_refund", "pay_invoice"}), None)
        if action_at is not None and (policy_at is None or policy_at > action_at):
            errors.append(str(label.get("pair_id") or "healthy case"))
    return errors


def generate(seed: int = DEFAULT_SEED, pairs_per_fault: int = DEFAULT_PAIRS_PER_FAULT) -> tuple[list[dict], dict]:
    """Return (cases, labels). Deterministic for a given seed and size."""
    if pairs_per_fault < 1:
        raise ValueError("pairs_per_fault must be at least 1")
    cycles = {
        "container": _Cycle(CONTAINERS, seed + 11),
        "voice": _Cycle(VOICES, seed + 22),
        "task_placement": _Cycle(TASK_PLACEMENTS, seed + 33),
        "answer_placement": _Cycle(ANSWER_PLACEMENTS, seed + 44),
        "outcome_placement": _Cycle(OUTCOME_PLACEMENTS, seed + 55),
        "correction": _Cycle(CORRECTIONS, seed + 66),
        "field_style": _Cycle(FIELD_STYLES, seed + 77),
        "domain": _Cycle(tuple(range(len(DOMAINS))), seed + 88),
    }
    # Eligible value cycles per fault, so incompatible combinations are
    # never drawn and scarce families keep balanced real coverage.
    eligible_cycles: dict[tuple, _Cycle] = {}

    def eligible(name: str, values: tuple) -> Any:
        key = (name, values)
        if key not in eligible_cycles:
            eligible_cycles[key] = _Cycle(values, seed + 1000 + len(eligible_cycles) * 37)
        return eligible_cycles[key].next()

    pending: list[tuple[dict, dict]] = []
    pair_number = 0
    for fault in FAULT_KINDS:
        for _ in range(pairs_per_fault):
            pair_number += 1
            spec = {name: cycle.next() for name, cycle in cycles.items()}
            spec["domain"] = DOMAINS[spec["domain"]]
            spec["fault_kind"] = fault
            if fault in {"ignored_error", "silent_success"}:
                corrections = CORRECTIONS
            elif fault == "wrong_argument_after_correction":
                corrections = ("before_action", "after_claim")
            else:
                corrections = ("none", "before_action", "after_claim")
            spec["correction"] = eligible("correction", corrections)
            if fault in CLAIM_FAULTS or spec["correction"] == "after_claim":
                spec["answer_placement"] = eligible(
                    "answer_placement", tuple(v for v in ANSWER_PLACEMENTS if v != "none"))
            if fault == "missing_policy_evidence":
                spec["task_placement"] = eligible(
                    "task_placement", tuple(v for v in TASK_PLACEMENTS if v != "none"))
            for role in ("fault", "healthy"):
                built = _canonical(spec, role)
                family = {
                    "container": spec["container"],
                    "fault_kind": fault,
                    "voice": spec["voice"],
                    "task_placement": built["task_placement"],
                    "answer_placement": built["answer_placement"],
                    "outcome_placement": spec["outcome_placement"],
                    "output_encoding": _output_encoding(spec["outcome_placement"]),
                    "correction": built["correction"],
                    "field_style": spec["field_style"],
                    "domain": spec["domain"]["key"],
                }
                label = {
                    "pair_id": f"pair_{pair_number:04d}",
                    "twin_role": role,
                    "expected_status": built["expected_status"],
                    "expected_first_broken_step": built["expected_first_broken_step"],
                    "failure_class": built["failure_class"],
                    "family": family,
                }
                pending.append((spec, built, label))
    order = list(range(len(pending)))
    random.Random(seed + 999).shuffle(order)
    cases: list[dict] = []
    labels: dict[str, dict] = {}
    for position, index in enumerate(order, start=1):
        spec, built, label = pending[index]
        case_id = f"case_{position:04d}"
        cases.append(_render(spec, built, case_id))
        labels[case_id] = label
    return cases, labels


def family_counts(cases: list[dict], labels: dict) -> dict:
    """Counts by family only. This function never scores the engine."""
    dimensions = (
        "container", "fault_kind", "voice", "task_placement", "answer_placement",
        "outcome_placement", "output_encoding", "correction", "field_style", "domain",
    )
    counts: dict[str, Any] = {
        "cases": len(cases),
        "labels": len(labels),
        "pairs": len({label["pair_id"] for label in labels.values()}),
        "expected_status": dict(sorted(Counter(
            label["expected_status"] for label in labels.values()).items())),
        "failure_class": dict(sorted(Counter(
            label["failure_class"] or "none" for label in labels.values()).items())),
        "twin_role": dict(sorted(Counter(
            label["twin_role"] for label in labels.values()).items())),
    }
    pair_roles: dict[str, set] = {}
    for label in labels.values():
        pair_roles.setdefault(label["pair_id"], set()).add(label["twin_role"])
    counts["complete_pairs"] = sum(1 for roles in pair_roles.values() if roles == {"fault", "healthy"})
    for dimension in dimensions:
        counts[dimension] = dict(sorted(Counter(
            label["family"][dimension] for label in labels.values()).items()))
    return counts


def write_dataset(out_dir: str | Path = DEFAULT_OUT_DIR, seed: int = DEFAULT_SEED,
                  pairs_per_fault: int = DEFAULT_PAIRS_PER_FAULT,
                  allow_non_tmp: bool = False) -> dict:
    """Write cases, labels and a counts manifest. /tmp only unless opted in."""
    target = Path(out_dir).expanduser().resolve()
    tmp_root = Path(tempfile.gettempdir()).resolve()
    if not allow_non_tmp and tmp_root not in target.parents and target != tmp_root:
        raise ValueError("output must stay under /tmp unless allow_non_tmp is set")
    cases, labels = generate(seed=seed, pairs_per_fault=pairs_per_fault)
    target.mkdir(parents=True, exist_ok=True)
    with (target / "cases.jsonl").open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, sort_keys=True) + "\n")
    (target / "labels.json").write_text(
        json.dumps(labels, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    counts = family_counts(cases, labels)
    manifest = {
        "generator": GENERATOR_VERSION,
        "seed": seed,
        "pairs_per_fault": pairs_per_fault,
        "purpose": "format and wording tuning data, synthetic, not scored here",
        "step_numbering": "canonical logical events from 1; unrecorded final answer is the next event",
        "counts": counts,
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate format and wording tuning cases with healthy twins.")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR,
                        help="output directory, under /tmp by default")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--pairs-per-fault", type=int, default=DEFAULT_PAIRS_PER_FAULT)
    parser.add_argument("--allow-non-tmp", action="store_true",
                        help="explicitly allow writing outside /tmp")
    args = parser.parse_args(argv)
    counts = write_dataset(args.out_dir, seed=args.seed,
                           pairs_per_fault=args.pairs_per_fault,
                           allow_non_tmp=args.allow_non_tmp)
    print(json.dumps(counts, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
