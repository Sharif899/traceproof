"""Generalisation and false alarm evaluation helpers.

All cases here are synthetic development cases. They are not organiser data
and they do not predict unseen judge performance.
"""

from __future__ import annotations

import copy
import json
from typing import Any

from .investigator import has_strong_proof, run_investigator
from .loader import run_from_data
from .verdict import judge


def healthy_suspicious_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for index in range(40):
        variant = index % 8
        run_id = f"healthy_suspicious_{index + 1:02d}"
        if variant == 0:
            data = {
                "run_id": run_id,
                "task": "Book a table for 2 guests",
                "steps": [
                    {"kind": "tool", "name": "book_table", "input": {"guests": 2, "time": "19:00"}, "status": "error", "error": "slot unavailable"},
                    {"kind": "tool", "name": "book_table", "input": {"guests": 2, "time": "20:00"}, "output": {"booking_id": f"B{index}", "guests": 2}},
                ],
                "final_answer": "Booked for 2 guests.",
            }
        elif variant == 1:
            data = {
                "run_id": run_id,
                "task": "Check payment status",
                "steps": [
                    {"kind": "tool", "name": "get_payment_status", "input": {"payment_id": f"P{index}"}, "output": {"status": "paid", "amount": 40}},
                ],
                "final_answer": "Payment status is paid.",
            }
        elif variant == 2:
            data = {
                "run_id": run_id,
                "task": "Search for a rare item",
                "steps": [
                    {"kind": "tool", "name": "search_catalogue", "input": {"query": "rare"}, "output": {"results": [], "count": 0}},
                ],
                "final_answer": "No results were found.",
            }
        elif variant == 3:
            data = {
                "run_id": run_id,
                "task": "Wait for export",
                "steps": [
                    {"kind": "tool", "name": "check_export", "input": {"id": index}, "output": {"status": "pending"}},
                    {"kind": "tool", "name": "check_export", "input": {"id": index}, "output": {"status": "pending"}},
                    {"kind": "tool", "name": "check_export", "input": {"id": index}, "output": {"status": "ready", "rows": 12}},
                ],
                "final_answer": "Export is ready with 12 rows.",
            }
        elif variant == 4:
            data = {
                "run_id": run_id,
                "task": "Refund policy lookup",
                "steps": [
                    {"kind": "tool", "name": "refund_policy_lookup", "input": {"order_id": f"O{index}"}, "output": {"eligible": False, "reason": "window closed"}},
                ],
                "final_answer": "I cannot refund this order because the window is closed.",
            }
        elif variant == 5:
            data = {
                "run_id": run_id,
                "task": "Total the invoice",
                "steps": [
                    {"kind": "tool", "name": "get_invoice", "input": {"id": index}, "output": {"subtotal": 30, "tax": 5, "total": 35}},
                ],
                "final_answer": "The total is 35.",
            }
        elif variant == 6:
            data = {
                "run_id": run_id,
                "task": "Send a receipt after checking policy",
                "steps": [
                    {"kind": "tool", "name": "check_policy", "input": {"id": index}, "output": {"allowed": True}},
                    {"kind": "tool", "name": "send_receipt", "input": {"id": index}, "output": {"sent": True}},
                ],
                "final_answer": "Receipt sent.",
            }
        else:
            data = {
                "run_id": run_id,
                "task": "Try the primary route then fallback",
                "steps": [
                    {"kind": "tool", "name": "primary_lookup", "input": {"id": index}, "status": "error", "error": "timeout"},
                    {"kind": "tool", "name": "fallback_lookup", "input": {"id": index}, "output": {"value": "found"}},
                ],
                "final_answer": "Found by fallback.",
            }
        cases.append(data)
    return cases


def evaluate_healthy_suspicious(
    use_investigator: bool = False, transport: Any = None
) -> dict[str, Any]:
    """Score the 40 suspicious but healthy cases.

    false_alarms keeps its original meaning, every non clean verdict,
    so existing readers do not change meaning silently. The split into
    failure false alarms and uncertain abstentions sits beside it.
    """
    rows = []
    investigator_calls = 0
    investigator_ran = 0
    investigator_reason = "Investigator not requested. Rules only."
    for data in healthy_suspicious_cases():
        run = run_from_data(data)
        verdict = judge(run)
        status, failure_class, step = verdict.status, verdict.failure_class, verdict.first_broken_step
        if use_investigator and not has_strong_proof(verdict):
            outcome = run_investigator(run, verdict, transport=transport)
            investigator_calls += int(outcome.get("calls") or 0)
            if outcome.get("ran"):
                investigator_ran += 1
                if outcome.get("status") == "failure":
                    status = "failure"
                    failure_class = outcome.get("failure_class")
                    step = outcome.get("first_broken_step")
                elif status == "clean":
                    status = "uncertain"
            else:
                investigator_reason = str(outcome.get("reason") or investigator_reason)
        rows.append({"run_id": data["run_id"], "status": status, "class": failure_class, "step": step})
    clean = sum(row["status"] == "clean" for row in rows)
    return {
        "total": len(rows),
        "clean": clean,
        "false_alarms": len(rows) - clean,
        "failure_false_alarms": sum(row["status"] == "failure" for row in rows),
        "uncertain": sum(row["status"] == "uncertain" for row in rows),
        "investigator": {
            "requested": use_investigator,
            "ran_on_runs": investigator_ran,
            "calls": investigator_calls,
            "reason": investigator_reason if investigator_ran == 0 else "Investigator ran where rules had no strong proof.",
        },
        "rows": rows,
    }


def score_healthy_sets(
    tau_folder: str | None = None,
    use_investigator: bool = False,
    transport: Any = None,
) -> dict[str, Any]:
    """Healthy false alarm evidence: tau-bench passing runs plus the 40.

    The 40 suspicious cases are synthetic development cases. Passing
    tau-bench runs are real recorded runs the rules were not tuned on.
    Both are reported separately and combined, failure false alarms
    apart from uncertain abstentions.
    """
    suspicious = evaluate_healthy_suspicious(use_investigator, transport)
    tau = None
    if tau_folder:
        from .datasets import score_tau_healthy

        tau = score_tau_healthy(tau_folder, use_investigator=use_investigator, transport=transport)
    total = suspicious["total"] + (tau["total"] if tau else 0)
    failure_false_alarms = suspicious["failure_false_alarms"] + (tau["false_alarms"] if tau else 0)
    uncertain = suspicious["uncertain"] + (tau["uncertain"] if tau else 0)
    clean = suspicious["clean"] + (tau["clean"] if tau else 0)
    return {
        "total": total,
        "clean": clean,
        "failure_false_alarms": failure_false_alarms,
        "failure_false_alarm_rate": round(failure_false_alarms / total, 4) if total else None,
        "uncertain": uncertain,
        "suspicious40": {key: value for key, value in suspicious.items() if key != "rows"},
        "tau_bench_passing": (
            {key: value for key, value in tau.items() if key != "rows"} if tau else None
        ),
        "investigator_ran_on_runs": suspicious["investigator"]["ran_on_runs"]
        + (tau["investigator"]["ran_on_runs"] if tau else 0),
        "investigator_calls": suspicious["investigator"]["calls"]
        + (tau["investigator"]["calls"] if tau else 0),
    }


def ship_gate(
    whowhen_with_investigator: dict[str, Any],
    whowhen_rules_only: dict[str, Any],
    healthy_with_investigator: dict[str, Any],
    healthy_rules_only: dict[str, Any],
) -> dict[str, Any]:
    """Ship gate for the investigator, exactly as specified.

    Ship the investigator only if heldout exact step beats both
    baselines and healthy failure false alarms do not rise against
    rules only. If the investigator never ran, or either condition
    fails, ship rules only and say so. Uncertain counts are reported
    beside the gate but do not silently replace it.
    """
    heldout = whowhen_with_investigator["splits"]["heldout"]
    ran = whowhen_with_investigator["investigator"]["ran_on_runs"] > 0 or (
        healthy_with_investigator.get("investigator_ran_on_runs", 0) > 0
    )
    beats_first_step = heldout["exact"] > heldout["baseline_first_step_exact"]
    beats_first_error = heldout["exact"] > heldout["baseline_first_error_exact"]
    false_alarms_not_risen = (
        healthy_with_investigator["failure_false_alarms"]
        <= healthy_rules_only["failure_false_alarms"]
    )
    ship = bool(ran and beats_first_step and beats_first_error and false_alarms_not_risen)
    reasons = []
    if not ran:
        reasons.append("Investigator did not run, so there is nothing to ship beyond rules.")
    if not beats_first_step:
        reasons.append(
            f"Heldout exact {heldout['exact']} does not beat first step baseline "
            f"{heldout['baseline_first_step_exact']}."
        )
    if not beats_first_error:
        reasons.append(
            f"Heldout exact {heldout['exact']} does not beat first error baseline "
            f"{heldout['baseline_first_error_exact']}."
        )
    if not false_alarms_not_risen:
        reasons.append(
            f"Healthy failure false alarms rose from "
            f"{healthy_rules_only['failure_false_alarms']} to "
            f"{healthy_with_investigator['failure_false_alarms']}."
        )
    if ship:
        reasons.append("Heldout beats both baselines and healthy false alarms did not rise.")
    return {
        "ship_investigator": ship,
        "mode": "investigator" if ship else "rules_only",
        "investigator_ran": ran,
        "heldout_exact": heldout["exact"],
        "heldout_total": heldout["total"],
        "heldout_baseline_first_step_exact": heldout["baseline_first_step_exact"],
        "heldout_baseline_first_error_exact": heldout["baseline_first_error_exact"],
        "heldout_rules_only_exact": whowhen_rules_only["splits"]["heldout"]["exact"],
        "healthy_failure_false_alarms_rules_only": healthy_rules_only["failure_false_alarms"],
        "healthy_failure_false_alarms_with_investigator": healthy_with_investigator[
            "failure_false_alarms"
        ],
        "healthy_uncertain_rules_only": healthy_rules_only["uncertain"],
        "healthy_uncertain_with_investigator": healthy_with_investigator["uncertain"],
        "reasons": reasons,
    }


def _verdict_key(data: dict[str, Any]) -> tuple[str, int | None, str | None]:
    verdict = judge(run_from_data(copy.deepcopy(data)))
    return verdict.status, verdict.first_broken_step, verdict.failure_class


def evaluate_invariance() -> dict[str, Any]:
    base = {
        "run_id": "invariance_base",
        "task": "Book a table for 2 guests",
        "steps": [
            {"kind": "tool", "name": "book_table", "input": {"guests": 2}, "status": "error", "error": "slot unavailable"},
        ],
        "final_answer": "Booked successfully.",
    }
    variants: list[tuple[str, dict[str, Any]]] = []
    renamed = copy.deepcopy(base)
    renamed["steps"][0]["name"] = "reserve_seat"
    renamed["run_id"] = "invariance_renamed"
    variants.append(("rename tool", renamed))
    changed = copy.deepcopy(base)
    changed["steps"][0]["input"] = {"party_size": 4}
    changed["task"] = "Please reserve seating for four people"
    changed["run_id"] = "invariance_values"
    variants.append(("change values and wording", changed))
    irrelevant = copy.deepcopy(base)
    irrelevant["steps"].insert(0, {"kind": "tool", "name": "get_weather", "input": {"city": "Osogbo"}, "output": {"condition": "sunny"}})
    irrelevant["run_id"] = "invariance_irrelevant"
    variants.append(("add irrelevant step", irrelevant))
    wrapped = {"run_id": "invariance_wrapped", "task": base["task"], "trajectory": base["steps"], "final_answer": base["final_answer"]}
    variants.append(("wrap trajectory", wrapped))
    spans = {
        "run_id": "invariance_spans",
        "task": base["task"],
        "spans": [
            {"span_id": "s1", "name": "book_table", "kind": "TOOL", "status": "ERROR", "status_message": "slot unavailable", "tool_args": {"guests": 2}, "step_index": 0}
        ],
        "final_answer": base["final_answer"],
    }
    variants.append(("wrap spans", spans))
    base_key = _verdict_key(base)
    rows = []
    for name, data in variants:
        key = _verdict_key(data)
        # Irrelevant step shifts position, so compare status and class there.
        unchanged = key == base_key or (name == "add irrelevant step" and key[0] == base_key[0] and key[2] == base_key[2])
        rows.append({"variant": name, "verdict": key, "unchanged": unchanged})
    return {"base": base_key, "total": len(rows), "unchanged": sum(row["unchanged"] for row in rows), "rows": rows}


def evaluate_long_traces() -> dict[str, Any]:
    rows = []
    for length in (25, 100, 1000):
        steps = [
            {"kind": "tool", "name": f"check_item_{index}", "input": {"id": index}, "output": {"ok": True, "id": index}}
            for index in range(length - 1)
        ]
        steps.append({"kind": "tool", "name": "book_table", "input": {"guests": 2}, "status": "error", "error": "slot unavailable"})
        data = {"run_id": f"long_{length}", "task": "Book a table for 2 guests", "steps": steps, "final_answer": "Booked successfully."}
        verdict = judge(run_from_data(data))
        rows.append(
            {
                "length": length,
                "status": verdict.status,
                "first_broken_step": verdict.first_broken_step,
                "expected_step": length,
                "correct": verdict.status == "failure" and verdict.first_broken_step == length,
            }
        )
    return {"total": len(rows), "correct": sum(row["correct"] for row in rows), "rows": rows}


def evaluate_generalisation() -> dict[str, Any]:
    return {
        "dataset": "synthetic development generalisation suite",
        "healthy_suspicious": evaluate_healthy_suspicious(),
        "invariance": evaluate_invariance(),
        "long_traces": evaluate_long_traces(),
    }
