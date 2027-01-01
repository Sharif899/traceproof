"""TraceProof core models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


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

    def evidence(self, limit: int = 220) -> str:
        parts = [f"step {self.number}", self.kind, self.name]
        if self.status:
            parts.append(f"status={self.status}")
        if self.error:
            parts.append(f"error={self.error}")
        if self.input not in (None, "", {}, []):
            parts.append(f"input={self.input!r}")
        if self.output not in (None, "", {}, []):
            parts.append(f"output={self.output!r}")
        text = " | ".join(str(part) for part in parts if part)
        return text[:limit]


@dataclass(frozen=True)
class Run:
    run_id: str
    task: str
    steps: tuple[Step, ...]
    final_answer: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    source_shape: str = "unknown"


@dataclass(frozen=True)
class Finding:
    step: int
    failure_class: str
    confidence: float
    reason: str
    evidence: tuple[str, ...]
    severity: str = "high"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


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

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = list(self.evidence)
        data["findings"] = [finding.to_dict() for finding in self.findings]
        return data
