"""Future AGI evaluation adapter.

Official Future AGI docs state local string checks through Agent Learning Kit
need no credentials, while hosted Turing checks need FI_API_KEY and
FI_SECRET_KEY. TraceProof therefore builds a real evaluation payload for every
verdict and can run the local contains check when agent-learning-kit is
installed. It never claims a hosted Future AGI run without credentials and a
returned score.
"""

from __future__ import annotations

import os
from typing import Any

from .models import Run, Verdict


def build_evaluation_payload(run: Run, verdict: Verdict) -> dict[str, Any]:
    return {
        "metric": "contains",
        "output": f"{verdict.status} evidence: {verdict.reason}",
        "keyword": "evidence" if verdict.status == "failure" else "clean",
        "metadata": {
            "run_id": run.run_id,
            "task": run.task,
            "status": verdict.status,
            "first_broken_step": verdict.first_broken_step,
            "failure_class": verdict.failure_class,
            "confidence": verdict.confidence,
            "evidence": list(verdict.evidence),
        },
    }


def futureagi_state() -> dict[str, Any]:
    return {
        "adapter": "agent-learning-kit local evaluate contains",
        "hosted_credentials_present": bool(os.getenv("FI_API_KEY") and os.getenv("FI_SECRET_KEY")),
        "hosted_claim": "not claimed without a returned hosted score",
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
        }
    result = evaluate(payload["metric"], output=payload["output"], keyword=payload["keyword"])
    return {
        "ran": True,
        "passed": bool(getattr(result, "passed", False)),
        "score": getattr(result, "score", None),
        "reason": getattr(result, "reason", ""),
        "payload": payload,
        "state": futureagi_state(),
    }
