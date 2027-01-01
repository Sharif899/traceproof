"""Typed evidence ledger: constraints, provenance, effects and claims.

This is the judge visible chain. Constraints come from task and metadata
with source text. Provenance records where each identifier, amount and
recipient first appeared and whether it is tainted as model only. Effects
record which successful calls could have produced an outcome, which failed,
and which recovered. Detectors in checks.py remain the accusation path;
the ledger explains and disproves, and is the migration target for small
independent detectors. Legacy checks stay as fallback until the ledger
detectors beat them on a sealed set.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from .claims import extract_claims
from .models import Run

IDENTIFIER_RE = re.compile(r"\b[A-Z]{1,5}[-_]?\d{2,}[A-Z0-9_-]*\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
NUMBER_RE = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?")


@dataclass(frozen=True)
class Constraint:
    kind: str
    value: str
    source: str
    source_text: str


@dataclass(frozen=True)
class ProvenanceEntry:
    value: str
    kind: str
    first_seen: str
    step: int | None
    tainted: bool
    reason: str


@dataclass(frozen=True)
class Effect:
    step: int
    tool: str
    state_change: str
    outcome: str
    recovered_by: int | None


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str)


def build_ledger(run: Run) -> dict[str, Any]:
    # Import here to avoid a cycle: checks imports models only.
    from .checks import _is_error, _is_mutating, _is_tool_success, _relevant_recovery, _task_values

    constraints: list[Constraint] = []
    task_values = _task_values(run)
    for key, value in sorted(task_values.items()):
        if key in {"identifiers", "people_names"}:
            for item in value:
                constraints.append(Constraint(key, str(item), "task", run.task[:240]))
        else:
            constraints.append(Constraint(key, str(value), "task", run.task[:240]))
    for key in ("required_steps", "required_tools", "required_outcomes", "allowed_tools", "expected_state"):
        if run.metadata.get(key) is not None:
            constraints.append(Constraint(key, _text(run.metadata[key])[:240], "metadata", key))

    provenance: dict[tuple[str, str], ProvenanceEntry] = {}

    def record(value: str, kind: str, source: str, step: int | None) -> None:
        key = (kind, value.lower())
        if key not in provenance:
            provenance[key] = ProvenanceEntry(
                value=value,
                kind=kind,
                first_seen=source,
                step=step,
                tainted=source == "model_final",
                reason="Only the final answer contains this value." if source == "model_final" else f"First seen in {source}.",
            )

    def scan(text: str, source: str, step: int | None) -> None:
        for value in IDENTIFIER_RE.findall(text):
            record(value, "identifier", source, step)
        for value in EMAIL_RE.findall(text):
            record(value, "recipient", source, step)
        for match in NUMBER_RE.finditer(text):
            # Skip digits inside identifiers.
            if match.start() > 0 and text[match.start() - 1].isalpha():
                continue
            value = match.group(0)
            if source == "model_final" and re.fullmatch(r"[0-9]", value):
                continue
            record(value, "amount", source, step)

    scan(run.task, "task", None)
    for step in run.steps:
        source = "user" if step.kind == "user" or step.name.lower() == "user" else "tool_result" if step.kind == "tool" else "model_step"
        scan(_text(step.input), "tool_call" if step.kind == "tool" else source, step.number)
        scan(_text(step.output), source, step.number)
    scan(run.final_answer, "model_final", len(run.steps) + 1 if run.final_answer else None)

    effects: list[Effect] = []
    for index, step in enumerate(run.steps):
        if step.kind != "tool":
            continue
        mutating = _is_mutating(step)
        if _is_error(step):
            recovery = _relevant_recovery(run, index)
            effects.append(Effect(step.number, step.name, "mutating" if mutating else "read", "failed", recovery.number if recovery else None))
        elif _is_tool_success(step):
            effects.append(Effect(step.number, step.name, "mutating" if mutating else "read", "succeeded", None))
        else:
            effects.append(Effect(step.number, step.name, "mutating" if mutating else "read", "unknown", None))

    claims = extract_claims(run.final_answer)
    load_check={
        "task_found": bool(run.task.strip()),
        "final_answer_found": bool(run.final_answer.strip()),
        "steps": len(run.steps),
        "tool_calls": sum(1 for step in run.steps if step.kind=="tool"),
        "errors": sum(1 for step in run.steps if _is_error(step)),
        "warnings": [name+" missing" for name,found in (("task",bool(run.task.strip())),("final_answer",bool(run.final_answer.strip())),("tool_calls",any(step.kind=="tool" for step in run.steps))) if not found],
    }
    tainted = [entry for entry in provenance.values() if entry.tainted]
    return {
        "constraints": [asdict(item) for item in constraints],
        "provenance": [asdict(item) for item in sorted(provenance.values(), key=lambda x: (x.step is None, x.step or 0, x.kind, x.value))],
        "tainted_values": [asdict(item) for item in tainted],
        "effects": [asdict(item) for item in effects],
        "claims": [claim.to_dict() for claim in claims],
        "load_check": load_check,
        "disprover": {
            "recovered_failures": [
                {"step": item.step, "recovered_by": item.recovered_by}
                for item in effects if item.outcome == "failed" and item.recovered_by
            ],
            "capable_successful_calls": [item.step for item in effects if item.state_change == "mutating" and item.outcome == "succeeded"],
            "note": "Before accusation, later correction, recovery, user permission and alternative sources are searched by the detectors. This ledger shows the chain.",
        },
    }
