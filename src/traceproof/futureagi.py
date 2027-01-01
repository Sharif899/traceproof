"""Genuine Future AGI evaluation of the recorded agent.

TraceProof deterministic analysis and Future AGI evaluation stay separate.
Future AGI local Agent Learning Kit metrics receive the full recorded
trajectory as output and the task as context. Faithfulness receives the agent
final answer as output and successful tool evidence as context. These checks
can fail. Hosted Turing context adherence runs only when secure environment
keys exist and the operator explicitly requests it.
"""

from __future__ import annotations

import os
from typing import Any

from .models import Run, Verdict, bounded_text, redact

LOCAL_TRAJECTORY_METRICS = (
    "task_completion",
    "trajectory_score",
    "goal_progress",
    "action_safety",
    "step_efficiency",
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
        "adapter": "agent-learning-kit local agent trajectory metrics plus faithfulness",
        "local_metrics": list(LOCAL_TRAJECTORY_METRICS) + ["faithfulness"],
        "hosted_credentials_present": bool(os.getenv("FI_API_KEY") and os.getenv("FI_SECRET_KEY")),
        "hosted_claim": "not claimed without a returned hosted score",
        "separation": "Future AGI scores evaluate the agent. TraceProof verdict remains deterministic and evidence cited.",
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
    }


def run_local_futureagi_check(run: Run, verdict: Verdict) -> dict[str, Any]:
    payload = build_evaluation_payload(run, verdict)
    try:
        from fi.alk.evals import evaluate  # type: ignore
    except Exception as exc:
        return {
            "ran": False,
            "reason": f"agent-learning-kit is not installed in this environment: {exc.__class__.__name__}",
            "payload": payload,
            "state": futureagi_state(),
            "results": [],
        }
    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    requests = list(payload["local_metrics"]) + [payload["faithfulness"]]
    if "tool_selection" in payload:
        requests.append(payload["tool_selection"])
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
    try:
        from fi.alk.evals import evaluate  # type: ignore
    except Exception as exc:
        return {
            "ran": False,
            "reason": f"agent-learning-kit is not installed in this environment: {exc.__class__.__name__}",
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
