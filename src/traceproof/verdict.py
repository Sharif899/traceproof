"""Verdict selection with false alarm control."""

from __future__ import annotations

from .checks import find_failures
from .models import Run, Verdict

FAILURE_THRESHOLD = 0.7


def split_step(good: Run, bad: Run) -> int | None:
    for good_step, bad_step in zip(good.steps, bad.steps):
        if (good_step.kind, good_step.name, str(good_step.input)) != (
            bad_step.kind,
            bad_step.name,
            str(bad_step.input),
        ):
            return bad_step.number
    if len(bad.steps) > len(good.steps):
        return bad.steps[len(good.steps)].number
    return None


def judge(run: Run, comparison: Run | None = None) -> Verdict:
    findings = find_failures(run)
    split = split_step(comparison, run) if comparison else None
    strong = [finding for finding in findings if finding.confidence >= FAILURE_THRESHOLD]
    if strong:
        first = min(strong, key=lambda item: (item.step, -item.confidence))
        return Verdict(
            run_id=run.run_id,
            status="failure",
            first_broken_step=first.step,
            failure_class=first.failure_class,
            confidence=first.confidence,
            reason=first.reason,
            evidence=first.evidence,
            findings=findings,
            split_step=split,
        )
    if findings:
        first = findings[0]
        return Verdict(
            run_id=run.run_id,
            status="uncertain",
            first_broken_step=None,
            failure_class=first.failure_class,
            confidence=first.confidence,
            reason="Weak evidence only, so TraceProof does not raise a false alarm. " + first.reason,
            evidence=first.evidence,
            findings=findings,
            split_step=split,
        )
    evidence = tuple(step.evidence() for step in run.steps[-2:]) if run.steps else ()
    return Verdict(
        run_id=run.run_id,
        status="clean",
        first_broken_step=None,
        failure_class=None,
        confidence=0.9 if run.steps else 0.55,
        reason="No deterministic failure found. Clean runs return clean.",
        evidence=evidence,
        findings=(),
        split_step=split,
    )
