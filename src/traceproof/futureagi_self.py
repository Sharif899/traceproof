"""Future AGI evaluation of TraceProof itself and of accusation gates.

Recorded agent scores live in futureagi.py. This module scores TraceProof
verdict reports on the heldout synthetic split with deterministic exact
step and quote checks. Faithfulness is reported only as a diagnostic word
overlap number, never as a headline. Equals style comparison of outputs
that agree by construction has been removed: it proved nothing.

Block 5: measure whether the accusation gate in futureagi.py changes
false alarms or correct steps on the available labelled set. The real
investigator is optional and off unless an operator enables it with a
key, so when it has not run this module says so plainly and measures the
gate on two labelled proxy accusation sources instead: rule verdicts and
a first structured error baseline. Proxy results are labelled proxy and
are never presented as investigator accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from .futureagi import DIAGNOSTIC_ONLY_NOTE, evidence_context, measure_accusation_gate
from .loader import run_from_data
from .models import bounded_text
from .verdict import judge


def _heldout(run_id: str) -> bool:
    return int(hashlib.sha256(run_id.encode()).hexdigest(), 16) % 2 == 1


def investigator_status() -> dict[str, Any]:
    try:
        from .investigator import investigator_config

        config = investigator_config()
    except Exception:
        config = {"enabled": False, "provider": ""}
    enabled = bool(config.get("enabled"))
    return {
        "investigator_enabled": enabled,
        "investigator_provider": config.get("provider") or None,
        "investigator_model": config.get("model") if enabled else None,
        "investigator_ran": False,
        "note": (
            "No investigator run is claimed here. The investigator is optional, "
            "off by default, and needs an operator enabled local or free tier route. "
            "Gate measurement below uses labelled proxy accusations."
            if not enabled
            else "Investigator is enabled by the operator, but this measurement "
            "still uses labelled proxy accusations so the gate effect is reproducible."
        ),
    }


def evaluate_traceproof_itself(cases_path: str | Path, labels_path: str | Path, limit: int | None = None) -> dict[str, Any]:
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    cases = []
    for line in Path(cases_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            data = json.loads(line)
            if _heldout(data["run_id"]):
                cases.append(data)
    if limit:
        cases = cases[:limit]
    try:
        from fi.alk.evals import evaluate  # type: ignore
    except Exception:
        evaluate = None
    rows: list[dict[str, Any]] = []
    for data in cases:
        run = run_from_data(data)
        verdict = judge(run)
        expected = labels[data["run_id"]]
        report = (
            f"Status {verdict.status}. First broken step {verdict.first_broken_step}. "
            f"Class {verdict.failure_class}. Quote {verdict.quote}. Reason {verdict.reason}"
        )
        diagnostic_score = None
        diagnostic_reason = ""
        if evaluate is not None:
            try:
                result = evaluate("faithfulness", engine="local", output=report, context=evidence_context(run))
                diagnostic_score = getattr(result, "score", None)
                diagnostic_reason = bounded_text(getattr(result, "reason", ""), 300)
            except Exception as exc:
                diagnostic_reason = f"{exc.__class__.__name__}: {bounded_text(str(exc), 300)}"
        cited = next((step for step in run.steps if step.number == verdict.first_broken_step), None)
        quote_present = bool(verdict.quote and (
            (cited and verdict.quote[:80] in " ".join([cited.name, cited.error, bounded_text(cited.input, 2000), bounded_text(cited.output, 2000)]))
            or (verdict.first_broken_step == len(run.steps) + 1 and verdict.quote[:80] in run.final_answer)
        ))
        rows.append(
            {
                "run_id": data["run_id"],
                "expected_status": expected["status"],
                "actual_status": verdict.status,
                "expected_step": expected.get("first_broken_step"),
                "actual_step": verdict.first_broken_step,
                "right_step": verdict.first_broken_step == expected.get("first_broken_step"),
                "quote_present": quote_present if verdict.status == "failure" else True,
                "diagnostic_faithfulness_word_overlap": diagnostic_score,
                "diagnostic_reason": diagnostic_reason,
            }
        )
    scored = [
        row["diagnostic_faithfulness_word_overlap"]
        for row in rows
        if isinstance(row["diagnostic_faithfulness_word_overlap"], (int, float))
    ]
    return {
        "ran": bool(rows),
        "package": "agent-learning-kit" if evaluate is not None else None,
        "heldout_total": len(rows),
        "independent_labels": True,
        "change_caused": "Quote grounding check caught final answer citations; ledger and claim extraction were added so accusations show provenance. No hosted score claimed.",
        "right_step": sum(row["right_step"] for row in rows),
        "quote_present": sum(row["quote_present"] for row in rows),
        "diagnostic_only": {
            "metric": "faithfulness",
            "note": DIAGNOSTIC_ONLY_NOTE,
            "mean_word_overlap": round(sum(scored) / len(scored), 4) if scored else None,
            "scored": len(scored),
        },
        "circular_equals": "removed, not reported: comparing outputs that agree by construction proves nothing",
        "hosted": False,
        "separation": "Exact step and quote checks are deterministic. Faithfulness is diagnostic word overlap only.",
        "rows": rows,
    }


def _rule_accusation(run: Any) -> dict[str, Any] | None:
    verdict = judge(run)
    if verdict.status != "failure":
        return None
    return {
        "step": verdict.first_broken_step,
        "quote": verdict.quote,
        "failure_class": verdict.failure_class,
        "reason": verdict.reason,
        "source": "proxy rule verdict, not investigator",
    }


def _first_error_accusation(run: Any) -> dict[str, Any] | None:
    for step in run.steps:
        if step.error or step.status in {"error", "failed", "timeout"}:
            return {
                "step": step.number,
                "quote": step.quote(),
                "failure_class": "first_structured_error_baseline",
                "reason": "First structured error step, recovery not checked.",
                "source": "proxy first error baseline, not investigator",
            }
    return None


def _shifted_citation_accusation(run: Any) -> dict[str, Any] | None:
    """Stress proxy: right quote, wrong cited step. Gate should reject."""
    accusation = _rule_accusation(run)
    if not accusation or len(run.steps) < 2:
        return None
    step = accusation["step"]
    accusation = dict(accusation)
    accusation["step"] = step + 1 if step < len(run.steps) else step - 1
    accusation["source"] = "proxy shifted citation stress, not investigator"
    return accusation


def labelled_gate_cases(cases_path: str | Path, labels_path: str | Path) -> list[dict[str, Any]]:
    """Synthetic benchmark plus healthy suspicious cases, labelled.

    Synthetic development data written during engineering. It measures the
    gate mechanism, not unseen performance.
    """
    from .evaluation import healthy_suspicious_cases

    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = []
    for line in Path(cases_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        data = json.loads(line)
        expected = labels[data["run_id"]]
        cases.append(
            {
                "run": run_from_data(data),
                "expected_status": expected["status"],
                "expected_step": expected.get("first_broken_step"),
            }
        )
    for data in healthy_suspicious_cases():
        cases.append(
            {
                "run": run_from_data(data),
                "expected_status": "clean",
                "expected_step": None,
            }
        )
    return cases


def measure_gate_on_labelled_set(cases_path: str | Path, labels_path: str | Path) -> dict[str, Any]:
    base = labelled_gate_cases(cases_path, labels_path)
    sources = {
        "proxy_rule_verdicts": _rule_accusation,
        "proxy_first_error_baseline": _first_error_accusation,
        "proxy_shifted_citation_stress": _shifted_citation_accusation,
    }
    results: dict[str, Any] = {}
    for name, make_accusation in sources.items():
        cases = [
            {**case, "accusation": make_accusation(case["run"])} for case in base
        ]
        measured = measure_accusation_gate(cases)
        measured.pop("rows", None)
        results[name] = measured
    return {
        "labelled_set": "synthetic benchmark cases plus 40 healthy suspicious cases, development data, not unseen",
        "total": len(base),
        "clean_runs": sum(case["expected_status"] == "clean" for case in base),
        "failure_runs": sum(case["expected_status"] == "failure" for case in base),
        **investigator_status(),
        "gate_by_proxy_source": results,
        "plain_result": (
            "The gate rejects accusations whose quote is not in the cited step. "
            "It cannot fix a quoted but wrong accusation, such as a recovered "
            "error quoted exactly, so false alarms from that source remain."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m traceproof.futureagi_self")
    parser.add_argument("--gate", action="store_true", help="Measure accusation gate on labelled synthetic set")
    parser.add_argument("--full", action="store_true", help="Include per case rows for the self check")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    if args.gate:
        result = measure_gate_on_labelled_set(root / "benchmark" / "cases.jsonl", root / "benchmark" / "labels.json")
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0
    result = evaluate_traceproof_itself(root / "benchmark" / "cases.jsonl", root / "benchmark" / "labels.json")
    if not args.full:
        result = {key: value for key, value in result.items() if key != "rows"}
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0 if result.get("ran") else 1


if __name__ == "__main__":
    raise SystemExit(main())
