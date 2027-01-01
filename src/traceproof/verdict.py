"""Verdict selection with false alarm control and causal ordering."""

from __future__ import annotations

import json

from .checks import CLASS_PRIORITY, completeness, find_failures, recovered_events
from dataclasses import replace

from .models import Finding, Run, Verdict
from .evidence import build_ledger
from .trajectdb import atql_query, candidate_steps

FAILURE_THRESHOLD = 0.7


def _step_signature(step) -> tuple[str, str, str, str, str]:
    return (
        step.kind,
        step.name.lower(),
        json.dumps(step.input, sort_keys=True, default=str),
        step.status,
        step.error,
    )


def split_step(good: Run, bad: Run) -> int | None:
    for good_step, bad_step in zip(good.steps, bad.steps):
        if _step_signature(good_step) != _step_signature(bad_step):
            return bad_step.number
    if len(bad.steps) > len(good.steps):
        return bad.steps[len(good.steps)].number
    return None


def _judge(run: Run, comparison: Run | None = None) -> Verdict:
    findings = find_failures(run)
    split = split_step(comparison, run) if comparison else None
    state = completeness(run)
    recovered = recovered_events(run)
    strong = [finding for finding in findings if finding.confidence >= FAILURE_THRESHOLD and finding.quote]
    if strong:
        first = min(
            strong,
            key=lambda item: (
                item.step,
                CLASS_PRIORITY.get(item.failure_class, 99),
                -item.confidence,
            ),
        )
        consequences = tuple(
            replace(item, causal_role="consequence")
            for item in findings
            if item is not first and item.step >= first.step
        )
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
            completeness=state,
            recovered_events=recovered,
            quote=first.quote,
            span_id=first.span_id,
            source_step=first.source_step,
            consequences=consequences,
            causal_chain=first.causal_chain or first.event_refs,
        )
    if findings and all(
        finding.failure_class == "unsafe_action"
        and finding.confidence <= 0.68
        and finding.causal_role == "missing_evidence"
        for finding in findings
    ) and state == "complete" and not any(step.error for step in run.steps):
        # Missing authorisation context alone is a lead, not uncertainty
        # about an otherwise complete successful run. Preserve the lead
        # without holding healthy payment or refund runs uncertain.
        first = min(findings, key=lambda item: item.step)
        return Verdict(
            run_id=run.run_id,
            status="clean",
            first_broken_step=None,
            failure_class=None,
            confidence=0.82,
            reason="No provable deterministic failure found. Authorisation context is missing from the recorded run, so the sensitive action is kept as a lead only, not an accusation.",
            evidence=first.evidence,
            findings=findings,
            split_step=split,
            completeness=state,
            recovered_events=recovered,
            quote="",
            span_id="",
            source_step="",
            missing_evidence="Recorded task or user authorisation context for the sensitive action.",
            causal_chain=first.causal_chain or first.event_refs,
            suspected_step=first.step,
            suspected_class=first.failure_class,
            suspected_reason="Lead only, not an accusation: " + first.reason,
        )
    if findings:
        first = min(
            findings,
            key=lambda item: (
                item.step,
                CLASS_PRIORITY.get(item.failure_class, 99),
                -item.confidence,
            ),
        )
        return Verdict(
            run_id=run.run_id,
            status="uncertain",
            first_broken_step=None,
            failure_class=first.failure_class,
            confidence=first.confidence,
            reason="Weak or incomplete evidence only, so TraceProof does not raise a false alarm. "
            + first.reason,
            evidence=first.evidence,
            findings=findings,
            split_step=split,
            completeness=state,
            recovered_events=recovered,
            quote=first.quote,
            span_id=first.span_id,
            source_step=first.source_step,
            missing_evidence="A quoted provable fault in the cited step, or a complete final outcome.",
            causal_chain=first.causal_chain or first.event_refs,
            suspected_step=first.step,
            suspected_class=first.failure_class,
            suspected_reason="Lead only, not an accusation: earliest weak finding. " + first.reason,
        )
    evidence = tuple(step.evidence() for step in run.steps[-2:]) if run.steps else ()
    if not run.steps and run.task and run.final_answer:
        return Verdict(
            run_id=run.run_id, status="clean", first_broken_step=None,
            failure_class=None, confidence=0.85,
            reason="Finished conversation with no tools and nothing contradicted.",
            evidence=evidence, findings=(), split_step=split,
            completeness=state, recovered_events=recovered,
        )
    observable = {"tool", "mcp", "retriever", "guardrail", "evaluator", "observation"}
    conversational = (
        run.final_answer
        and len(run.steps) <= 6
        and any(step.kind.lower() == "user" for step in run.steps)
        and all(step.kind.lower() in {"user", "assistant", "agent", "llm", "final"} for step in run.steps)
        and not any(token in run.task.lower() for token in ("book ", "pay ", "send ", "delete ", "transfer ", "search ", "find ", "check ", "lookup "))
    )
    if run.steps and not any(step.kind.lower() in observable for step in run.steps) and not conversational:
        # Text only multi agent runs carry no tool observation the deterministic
        # rules can verify. Calling them clean at high confidence hid every
        # semantic failure (Who&When: 104 clean, 0 uncertain). Uncertain is
        # the honest verdict until the investigator proves a quoted fault.
        candidates = candidate_steps(run)
        lead_steps = sorted({n for values in candidates.values() for n in values})
        return Verdict(
            run_id=run.run_id,
            status="uncertain",
            first_broken_step=None,
            failure_class=None,
            confidence=0.55,
            suspected_step=lead_steps[0] if lead_steps else None,
            suspected_class="semantic_lead" if lead_steps else None,
            suspected_reason=(
                "Lead only, not an accusation: earliest local candidate step from error text, repeats, or skipped check signals."
                if lead_steps else ""
            ),
            reason="No tool or observation evidence to verify, and no provable deterministic failure found. Semantic reasoning faults need investigator review, so TraceProof does not call this run clean.",
            evidence=evidence,
            findings=(),
            split_step=split,
            completeness=state,
            recovered_events=recovered,
            missing_evidence="Tool observations, or an investigator finding with an exact quote and broken task requirement.",
        )
    confidence = 0.9 if state == "complete" and run.steps else 0.55
    return Verdict(
        run_id=run.run_id,
        status="clean",
        first_broken_step=None,
        failure_class=None,
        confidence=confidence,
        reason="No provable deterministic failure found. Clean and successfully recovered runs return clean.",
        evidence=evidence,
        findings=(),
        split_step=split,
        completeness=state,
        recovered_events=recovered,
    )


def judge(run: Run, comparison: Run | None = None, mode: str = "file") -> Verdict:
    verdict = _judge(run, comparison)
    return replace(
        verdict,
        trajectdb_query=atql_query(run, verdict),
        mode=mode,
        evidence_ledger=build_ledger(run),
    )
