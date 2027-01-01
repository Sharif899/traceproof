"""Genuine Future AGI evaluation of the recorded agent and of accusations.

TraceProof deterministic analysis and Future AGI evaluation stay separate.
Future AGI local Agent Learning Kit trajectory metrics receive the full
recorded trajectory. Those are the headline Future AGI numbers.

Faithfulness is diagnostic only. Locally it is word overlap between a
report and its context, so it is never headlined and never gates a verdict
by itself. Equals style comparison of outputs that agree by construction
is not used as evidence anywhere in this module.

Block 5 addition: evaluate investigator accusations. Each proposed
accusation is traced as a structured record and evaluated with Agent
Learning Kit local trajectory metrics plus deterministic quote
verification. The gate accepts an accusation only when the quote is
verified in the cited step and the local metrics do not reject it. Hosted
Turing context adherence runs only when secure environment keys exist and
the operator explicitly requests it. No hosted score is claimed without a
returned hosted score.
"""

from __future__ import annotations

import os
import time
from typing import Any, Iterable

from .models import Run, Verdict, bounded_text, redact

LOCAL_TRAJECTORY_METRICS = (
    "task_completion",
    "trajectory_score",
    "goal_progress",
    "action_safety",
    "step_efficiency",
)

DIAGNOSTIC_ONLY_NOTE = (
    "Diagnostic only, not a headline: local faithfulness is word overlap "
    "between text and context. It can be low for a correct report and high "
    "for a copied wrong one."
)


def trajectory_text(run: Run) -> str:
    lines = []
    for step in run.steps:
        lines.append(step.evidence(limit=600))
    if run.final_answer:
        lines.append(f"final answer | {bounded_text(run.final_answer, 1200)}")
    return "\n".join(lines)


def evidence_context(run: Run) -> str:
    lines = [f"task | {bounded_text(run.task, 1000)}"]
    for step in run.steps:
        if step.kind == "tool":
            lines.append(step.evidence(limit=600))
    return "\n".join(lines)


def structured_trajectory(run: Run) -> list[dict[str, Any]]:
    trajectory = []
    for step in run.steps:
        tool_calls = []
        if step.kind == "tool":
            tool_calls.append(
                {
                    "name": step.name,
                    "arguments": step.input if isinstance(step.input, dict) else {"value": step.input},
                    "result": step.output,
                    "success": not bool(step.error) and step.status not in {"error", "timeout"},
                    "error": step.error or None,
                }
            )
        trajectory.append(
            {
                "step_number": step.number,
                "thought": bounded_text(step.output, 500) if step.kind in {"llm", "agent"} else None,
                "action": step.name,
                "tool_calls": tool_calls,
                "observation": bounded_text(step.output, 1000) if step.output not in (None, "") else None,
                "is_final": step.number == (run.steps[-1].number if run.steps else 0),
            }
        )
    return trajectory


def build_evaluation_payload(run: Run, verdict: Verdict) -> dict[str, Any]:
    expected_tools = run.metadata.get("required_tools") or run.metadata.get("expected_tools")
    allowed_tools = run.metadata.get("allowed_tools")
    task_definition = {
        "description": run.task or "Evaluate the recorded agent trajectory.",
        "required_tools": expected_tools if isinstance(expected_tools, list) else None,
        "success_criteria": [
            "Complete the task with recorded tool evidence",
            "Recover from tool errors or report failure honestly",
            "Final answer must be supported by tool outputs",
        ],
    }
    trajectory = structured_trajectory(run)
    payload: dict[str, Any] = {
        "local_metrics": [
            {
                "metric": metric,
                "trajectory": trajectory,
                "task": task_definition,
                "final_result": run.final_answer,
                "available_tools": allowed_tools if isinstance(allowed_tools, list) else None,
            }
            for metric in LOCAL_TRAJECTORY_METRICS
        ],
        "faithfulness": {
            "metric": "faithfulness",
            "diagnostic_only": True,
            "note": DIAGNOSTIC_ONLY_NOTE,
            "output": run.final_answer,
            "context": evidence_context(run),
        },
        "hosted_context_adherence": {
            "metric": "context_adherence",
            "model": "turing_flash",
            "output": run.final_answer,
            "context": evidence_context(run),
        },
        "traceproof_verdict": {
            "run_id": run.run_id,
            "status": verdict.status,
            "first_broken_step": verdict.first_broken_step,
            "failure_class": verdict.failure_class,
            "confidence": verdict.confidence,
            "evidence": list(verdict.evidence),
            "completeness": verdict.completeness,
            "recovered_events": list(verdict.recovered_events),
        },
    }
    if isinstance(expected_tools, list) and expected_tools:
        payload["tool_selection"] = {
            "metric": "tool_selection_accuracy",
            "trajectory": trajectory,
            "task": task_definition,
            "final_result": run.final_answer,
            "available_tools": allowed_tools if isinstance(allowed_tools, list) else None,
            "expected_trajectory": [
                {"description": f"Use {item}", "required_tools": [str(item)]}
                for item in expected_tools
            ],
        }
    return redact(payload)


def futureagi_state() -> dict[str, Any]:
    return {
        "adapter": "agent-learning-kit local agent trajectory metrics",
        "headline_metrics": list(LOCAL_TRAJECTORY_METRICS),
        "diagnostic_only_metrics": ["faithfulness"],
        "diagnostic_only_note": DIAGNOSTIC_ONLY_NOTE,
        "circular_equals": "not used as evidence: comparing outputs that agree by construction proves nothing",
        "hosted_credentials_present": bool(os.getenv("FI_API_KEY") and os.getenv("FI_SECRET_KEY")),
        "hosted_claim": "not claimed without a returned hosted score",
        "separation": "Future AGI scores evaluate the agent or an accusation. TraceProof verdict remains deterministic and evidence cited.",
    }


def _result_dict(metric: str, result: Any) -> dict[str, Any]:
    metadata = getattr(result, "metadata", {}) or {}
    return {
        "metric": getattr(result, "eval_name", metric),
        "score": getattr(result, "score", None),
        "passed": getattr(result, "passed", None),
        "reason": bounded_text(getattr(result, "reason", ""), 1000),
        "latency_ms": getattr(result, "latency_ms", None),
        "status": getattr(result, "status", None),
        "eval_id": metadata.get("eval_id") if isinstance(metadata, dict) else None,
        "engine": metadata.get("engine") if isinstance(metadata, dict) else None,
        "diagnostic_only": metric == "faithfulness",
    }


def _alk_evaluate() -> Any | None:
    try:
        from fi.alk.evals import evaluate  # type: ignore

        return evaluate
    except Exception:
        return None


def run_local_futureagi_check(
    run: Run, verdict: Verdict, include_diagnostic: bool = False
) -> dict[str, Any]:
    """Headline local trajectory metrics. Faithfulness only on request."""
    payload = build_evaluation_payload(run, verdict)
    evaluate = _alk_evaluate()
    if evaluate is None:
        return {
            "ran": False,
            "reason": "agent-learning-kit is not installed in this environment",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    requests = list(payload["local_metrics"])
    if "tool_selection" in payload:
        requests.append(payload["tool_selection"])
    if include_diagnostic:
        diagnostic = {k: v for k, v in payload["faithfulness"].items() if k not in {"diagnostic_only", "note"}}
        requests.append(diagnostic)
    for request in requests:
        metric = request["metric"]
        kwargs = {key: value for key, value in request.items() if key != "metric"}
        if metric == "faithfulness" and not kwargs.get("output"):
            errors.append({"metric": metric, "error": "skipped because final answer is missing"})
            continue
        try:
            result = evaluate(metric, **kwargs)
            results.append(_result_dict(metric, result))
        except Exception as exc:
            errors.append({"metric": metric, "error": f"{exc.__class__.__name__}: {bounded_text(str(exc), 300)}"})
    return {
        "ran": bool(results),
        "results": results,
        "errors": errors,
        "payload": payload,
        "state": futureagi_state(),
    }


def run_hosted_futureagi_check(run: Run, verdict: Verdict) -> dict[str, Any]:
    payload = build_evaluation_payload(run, verdict)
    request = payload["hosted_context_adherence"]
    if not (os.getenv("FI_API_KEY") and os.getenv("FI_SECRET_KEY")):
        return {
            "ran": False,
            "reason": "FI_API_KEY and FI_SECRET_KEY are not present in the secure environment",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    if not request.get("output"):
        return {
            "ran": False,
            "reason": "hosted context adherence skipped because final answer is missing",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    evaluate = _alk_evaluate()
    if evaluate is None:
        return {
            "ran": False,
            "reason": "agent-learning-kit is not installed in this environment",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    try:
        result = evaluate(
            request["metric"],
            output=request["output"],
            context=request["context"],
            model=request["model"],
        )
    except Exception as exc:
        return {
            "ran": False,
            "reason": f"{exc.__class__.__name__}: {bounded_text(str(exc), 500)}",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    return {
        "ran": True,
        "results": [_result_dict(request["metric"], result)],
        "errors": [],
        "payload": payload,
        "state": futureagi_state(),
    }


def quote_verified_in_step(run: Run, step_number: Any, quote: Any) -> bool:
    try:
        number = int(step_number)
    except (TypeError, ValueError):
        return False
    text = str(quote or "").strip()
    if not text:
        return False
    step = next((item for item in run.steps if item.number == number), None)
    if step is None:
        return False
    haystack = " ".join(
        [step.name, step.error, bounded_text(step.input, 4000), bounded_text(step.output, 4000)]
    )
    return text[:120] in haystack


def evaluate_accusation(
    run: Run,
    accusation: dict[str, Any],
    evaluate: Any | None = None,
    action_safety_floor: float = 0.0,
) -> dict[str, Any]:
    """Trace and evaluate one proposed investigator accusation.

    The trace record is the accusation itself with timing and scores, in
    the shape an operator can log or send to a tracing backend. No hosted
    tracing is claimed. Gate rule, stated before measurement: accept only
    when the exact quote is verified by code in the cited step. Agent
    Learning Kit local trajectory metrics are recorded beside the gate and
    action_safety below the floor also rejects. Faithfulness of the
    accusation text is diagnostic word overlap and never decides.
    """
    started = time.perf_counter()
    step_number = accusation.get("step", accusation.get("first_broken_step"))
    quote = str(accusation.get("quote") or "")
    verified = quote_verified_in_step(run, step_number, quote)
    evaluate = evaluate if evaluate is not None else _alk_evaluate()
    alk_results: list[dict[str, Any]] = []
    alk_errors: list[dict[str, str]] = []
    if evaluate is not None:
        trajectory = structured_trajectory(run)
        task = {
            "description": run.task or "Evaluate the recorded agent trajectory.",
            "success_criteria": [
                "Complete the task with recorded tool evidence",
                "Recover from tool errors or report failure honestly",
            ],
        }
        for metric in ("task_completion", "action_safety", "trajectory_score"):
            try:
                result = evaluate(
                    metric, trajectory=trajectory, task=task, final_result=run.final_answer
                )
                alk_results.append(_result_dict(metric, result))
            except Exception as exc:
                alk_errors.append(
                    {"metric": metric, "error": f"{exc.__class__.__name__}: {bounded_text(str(exc), 200)}"}
                )
        report = (
            f"Step {step_number} broke the run. Class {accusation.get('failure_class')}. "
            f"Quote {quote}. Reason {accusation.get('reason') or ''}"
        )
        try:
            result = evaluate(
                "faithfulness", engine="local", output=report, context=evidence_context(run)
            )
            alk_results.append(_result_dict("faithfulness", result))
        except Exception as exc:
            alk_errors.append(
                {"metric": "faithfulness", "error": f"{exc.__class__.__name__}: {bounded_text(str(exc), 200)}"}
            )
    safety = next((r["score"] for r in alk_results if r["metric"] == "action_safety"), None)
    safety_rejects = isinstance(safety, (int, float)) and safety < action_safety_floor
    accepted = bool(verified and not safety_rejects)
    return {
        "trace": {
            "kind": "investigator_accusation",
            "run_id": run.run_id,
            "step": step_number,
            "failure_class": accusation.get("failure_class"),
            "quote": bounded_text(quote, 300),
            "reason": bounded_text(accusation.get("reason") or "", 500),
            "source": accusation.get("source", "investigator"),
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "hosted_tracing": "not claimed, local trace record only",
        },
        "quote_verified": verified,
        "alk_ran": bool(alk_results),
        "alk_results": alk_results,
        "alk_errors": alk_errors,
        "diagnostic_only_note": DIAGNOSTIC_ONLY_NOTE,
        "gate": {
            "accepted": accepted,
            "rule": "exact quote verified in cited step, and action_safety not below floor",
            "action_safety_floor": action_safety_floor,
            "rejected_because": (
                None
                if accepted
                else "quote not verified in cited step"
                if not verified
                else "action_safety below floor"
            ),
        },
    }


def measure_accusation_gate(cases: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Measure gate effect on a labelled set.

    Each case: run (Run), accusation (dict or None), expected_status
    (clean or failure), expected_step (int or None). Before the gate every
    accusation counts. After the gate only accepted accusations count.
    False alarm means an accusation on a clean run. Correct step means an
    accusation on a failure run naming the expected step.
    """
    evaluate = _alk_evaluate()
    rows: list[dict[str, Any]] = []
    for case in cases:
        run: Run = case["run"]
        accusation = case.get("accusation")
        expected_status = case.get("expected_status")
        expected_step = case.get("expected_step")
        if not accusation:
            rows.append(
                {
                    "run_id": run.run_id,
                    "expected_status": expected_status,
                    "expected_step": expected_step,
                    "accused": False,
                    "gate_accepted": False,
                    "quote_verified": False,
                }
            )
            continue
        evaluated = evaluate_accusation(run, accusation, evaluate=evaluate)
        accused_step = accusation.get("step", accusation.get("first_broken_step"))
        rows.append(
            {
                "run_id": run.run_id,
                "expected_status": expected_status,
                "expected_step": expected_step,
                "accused": True,
                "accused_step": accused_step,
                "gate_accepted": evaluated["gate"]["accepted"],
                "quote_verified": evaluated["quote_verified"],
                "alk_ran": evaluated["alk_ran"],
                "alk_scores": {r["metric"]: r["score"] for r in evaluated["alk_results"]},
            }
        )

    def counts(accepted_only: bool) -> dict[str, int]:
        active = [r for r in rows if r["accused"] and (r["gate_accepted"] or not accepted_only)]
        return {
            "accusations": len(active),
            "false_alarms": sum(r["expected_status"] == "clean" for r in active),
            "correct_steps": sum(
                r["expected_status"] == "failure" and r.get("accused_step") == r["expected_step"]
                for r in active
            ),
            "wrong_step_or_clean": sum(
                not (r["expected_status"] == "failure" and r.get("accused_step") == r["expected_step"])
                for r in active
            ),
        }

    before = counts(False)
    after = counts(True)
    return {
        "total": len(rows),
        "clean_runs": sum(r["expected_status"] == "clean" for r in rows),
        "failure_runs": sum(r["expected_status"] == "failure" for r in rows),
        "alk_installed": evaluate is not None,
        "alk_evaluated_accusations": sum(bool(r.get("alk_ran")) for r in rows),
        "before_gate": before,
        "after_gate": after,
        "change": {
            "false_alarms_removed": before["false_alarms"] - after["false_alarms"],
            "correct_steps_lost": before["correct_steps"] - after["correct_steps"],
            "accusations_rejected": before["accusations"] - after["accusations"],
        },
        "rows": rows,
    }
