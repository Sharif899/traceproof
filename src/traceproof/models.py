"""TraceProof core models with redacted evidence references."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

# One shared short identifier definition: R5 and R9 are identifiers.
IDENTIFIER_RE = re.compile(r"\b[A-Z]{1,5}[-_]?\d+[A-Z0-9_-]*\b")
SECRET_KEY_RE = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|authorization|cookie|private[_-]?key|credential|session)",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})\b"
)


def redact(value: Any, depth: int = 0) -> Any:
    if depth > 12:
        return "[truncated]"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in list(value.items())[:40]:
            key_text = str(key)
            result[key_text] = "[redacted]" if SECRET_KEY_RE.search(key_text) else redact(item, depth + 1)
        if len(value) > 40:
            result["_truncated_keys"] = len(value) - 40
        return result
    if isinstance(value, (list, tuple)):
        result_list = [redact(item, depth + 1) for item in list(value)[:40]]
        if len(value) > 40:
            result_list.append(f"[truncated {len(value) - 40} items]")
        return result_list
    if isinstance(value, str):
        cleaned = SECRET_VALUE_RE.sub("[redacted]", value)
        return cleaned[:500] + ("..." if len(cleaned) > 500 else "")
    return value


def bounded_text(value: Any, limit: int = 500) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        text = SECRET_VALUE_RE.sub("[redacted]", value)
    else:
        text = json.dumps(redact(value), sort_keys=True, default=str)
    return text[:limit] + ("..." if len(text) > limit else "")


@dataclass(frozen=True)
class Step:
    number: int
    kind: str
    name: str
    input: Any = None
    output: Any = None
    status: str = ""
    error: str = ""
    timestamp: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    event_id: str = ""
    parent_id: str = ""
    source_step: str = ""
    source_path: str = ""

    @property
    def ref(self) -> str:
        parts = [f"step {self.number}"]
        if self.event_id:
            parts.append(f"event {self.event_id}")
        if self.source_step and self.source_step != str(self.number):
            parts.append(f"source step {self.source_step}")
        return " ".join(parts)

    def evidence(self, limit: int = 360) -> str:
        parts = [self.ref, self.kind, self.name]
        if self.status:
            parts.append(f"status={self.status}")
        if self.error:
            parts.append(f"error={bounded_text(self.error, 180)}")
        if self.input not in (None, "", {}, []):
            parts.append(f"input={bounded_text(self.input, 220)}")
        if self.output not in (None, "", {}, []):
            parts.append(f"output={bounded_text(self.output, 220)}")
        return " | ".join(str(part) for part in parts if part)[:limit]

    def quote(self, limit: int = 240) -> str:
        def scalar_text(value):
            if isinstance(value, str) and value.strip():
                return SECRET_VALUE_RE.sub("[redacted]", value.strip())[:limit]
            if isinstance(value, dict):
                for key in ("error", "message", "reason", "status", "booking_id", "id", "total", "amount"):
                    if key in value and str(value[key]).strip():
                        return SECRET_VALUE_RE.sub("[redacted]", str(value[key]).strip())[:limit]
                for item in value.values():
                    text = scalar_text(item)
                    if text:
                        return text
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return str(value)
            return ""
        for candidate in (self.error, self.output, self.input, self.name):
            text = scalar_text(candidate)
            if text:
                return text
        return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "kind": self.kind,
            "name": self.name,
            "input": redact(self.input),
            "output": redact(self.output),
            "status": self.status,
            "error": bounded_text(self.error, 300),
            "timestamp": self.timestamp,
            "event_id": self.event_id,
            "parent_id": self.parent_id,
            "source_step": self.source_step,
            "source_path": self.source_path,
            "evidence": self.evidence(),
        }


@dataclass(frozen=True)
class Run:
    run_id: str
    task: str
    steps: tuple[Step, ...]
    final_answer: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    source_shape: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "task": bounded_text(self.task, 1000),
            "final_answer": bounded_text(self.final_answer, 2000),
            "source_shape": self.source_shape,
            "steps": [step.to_dict() for step in self.steps],
        }


@dataclass(frozen=True)
class Finding:
    step: int
    failure_class: str
    confidence: float
    reason: str
    evidence: tuple[str, ...]
    severity: str = "high"
    event_refs: tuple[str, ...] = ()
    causal_role: str = "origin"
    quote: str = ""
    span_id: str = ""
    source_step: str = ""
    causal_chain: tuple[str, ...] = ()
    suspected_step: int | None = None
    suspected_class: str | None = None
    suspected_reason: str = ""
    evidence_ledger: dict[str, Any] = field(default_factory=dict)
    run_position: int | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = list(self.evidence)
        data["event_refs"] = list(self.event_refs)
        data["causal_chain"] = list(self.causal_chain)
        return data


@dataclass(frozen=True)
class Verdict:
    run_id: str
    status: str
    first_broken_step: int | None
    failure_class: str | None
    confidence: float
    reason: str
    evidence: tuple[str, ...]
    findings: tuple[Finding, ...]
    split_step: int | None = None
    completeness: str = "complete"
    recovered_events: tuple[str, ...] = ()
    trajectdb_query: str = ""
    quote: str = ""
    span_id: str = ""
    source_step: str = ""
    mode: str = "file"
    missing_evidence: str = ""
    consequences: tuple[Finding, ...] = ()
    causal_chain: tuple[str, ...] = ()
    suspected_step: int | None = None
    suspected_class: str | None = None
    suspected_reason: str = ""
    evidence_ledger: dict[str, Any] = field(default_factory=dict)
    run_position: int | None = None
    numbering: str = "exclude_task"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = list(self.evidence)
        data["findings"] = [finding.to_dict() for finding in self.findings]
        data["recovered_events"] = list(self.recovered_events)
        data["consequences"] = [item.to_dict() for item in self.consequences]
        data["causal_chain"] = list(self.causal_chain)
        return data
