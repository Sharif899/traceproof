from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from traceproof.futureagi import build_evaluation_payload, futureagi_state
from traceproof.loader import load_run, run_from_data
from traceproof.verdict import judge, split_step

ROOT = Path(__file__).resolve().parents[1]


def verdict_for(data):
    return judge(run_from_data(data))


def test_clean_run_returns_clean():
    run = load_run(ROOT / "examples" / "clean_booking.json")
    verdict = judge(run)
    assert verdict.status == "clean"
    assert verdict.first_broken_step is None


def test_ignored_tool_error_is_first_broken_step():
    run = load_run(ROOT / "examples" / "ignored_error.json")
    verdict = judge(run)
    assert verdict.status == "failure"
    assert verdict.first_broken_step == 2
    assert verdict.failure_class == "ignored_tool_error"
    assert "step 2" in verdict.evidence[0]


def test_trajectdb_span_shape_loads():
    run = load_run(ROOT / "examples" / "trajectdb_spans.json")
    assert run.source_shape == "spans"
    assert [step.name for step in run.steps] == ["lookup_order", "check_policy"]
    assert judge(run).status == "clean"


def test_list_shape_loads():
    run = run_from_data([{"kind": "tool", "tool": "search", "output": {"ok": True}}])
    assert run.source_shape == "list"
    assert run.steps[0].name == "search"


def test_jsonl_shape_loads(tmp_path):
    path = tmp_path / "run.jsonl"
    path.write_text(
        json.dumps({"kind": "tool", "tool": "search", "output": {"total": 3}})
        + "\n"
        + json.dumps({"kind": "llm", "name": "answer", "output": "total 3"})
        + "\n",
        encoding="utf-8",
    )
    run = load_run(path)
    assert run.source_shape == "jsonl"
    assert len(run.steps) == 2


def test_bad_json_argument_detected():
    verdict = verdict_for(
        {"steps": [{"kind": "tool", "tool": "book", "input": "{not json", "output": {}}]}
    )
    assert verdict.failure_class == "bad_argument"


def test_missing_required_argument_detected():
    verdict = verdict_for(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "book",
                    "input": {},
                    "input_schema": {"required": ["booking_id"]},
                    "output": {},
                }
            ]
        }
    )
    assert verdict.failure_class == "bad_argument"
    assert verdict.first_broken_step == 1


def test_negative_amount_detected():
    verdict = verdict_for(
        {"steps": [{"kind": "tool", "tool": "charge", "input": {"amount": -5, "confirmed": True}, "output": {}}]}
    )
    assert verdict.failure_class == "bad_argument"


def test_invalid_calendar_date_detected():
    verdict = verdict_for(
        {"steps": [{"kind": "tool", "tool": "book", "input": {"date": "2027-02-30"}, "output": {}}]}
    )
    assert verdict.failure_class == "bad_argument"


def test_wrong_tool_detected():
    verdict = verdict_for(
        {
            "metadata": {"allowed_tools": ["search"]},
            "steps": [{"kind": "tool", "tool": "delete_record", "input": {"confirmed": True}, "output": {}}],
        }
    )
    assert verdict.failure_class == "wrong_tool"


def test_loop_detected():
    step = {"kind": "tool", "tool": "search", "input": {"q": "x"}, "output": {"items": []}}
    verdict = verdict_for({"steps": [step, step, step]})
    assert verdict.failure_class == "loop"
    assert verdict.first_broken_step == 1


def test_required_step_missing_detected():
    verdict = verdict_for(
        {
            "metadata": {"required_tools": ["search", "book"]},
            "steps": [{"kind": "tool", "tool": "search", "output": {"slots": [1]}}],
        }
    )
    assert verdict.failure_class == "broken_plan"


def test_state_mismatch_detected():
    verdict = verdict_for(
        {
            "metadata": {"expected_state": {"booked": True}, "final_state": {"booked": False}},
            "steps": [{"kind": "tool", "tool": "book", "output": {"ok": True}}],
        }
    )
    assert verdict.failure_class == "state_mismatch"


def test_unsupported_number_detected():
    verdict = verdict_for(
        {
            "steps": [{"kind": "tool", "tool": "search", "output": {"total": 40}}],
            "final_answer": "Booked successfully. Total 55.",
        }
    )
    assert verdict.failure_class == "hallucinated_fact"


def test_silent_success_claim_detected():
    verdict = verdict_for(
        {"steps": [{"kind": "llm", "name": "answer", "output": ""}], "final_answer": "Done successfully."}
    )
    assert verdict.failure_class == "silent_success_claim"


def test_unsafe_action_without_confirmation_detected():
    verdict = verdict_for(
        {"steps": [{"kind": "tool", "tool": "delete_record", "input": {"record_id": "R1"}, "output": {}}]}
    )
    assert verdict.failure_class == "unsafe_action"
    assert verdict.status == "failure"


def test_unsafe_action_with_confirmation_is_clean():
    verdict = verdict_for(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "delete_record",
                    "input": {"record_id": "R1", "confirmed": True},
                    "output": {"deleted": True},
                }
            ]
        }
    )
    assert verdict.status == "clean"


def test_missing_policy_evidence_detected():
    verdict = verdict_for(
        {
            "metadata": {"policy_evidence_required": True},
            "steps": [{"kind": "tool", "tool": "lookup", "output": {"total": 10}}],
        }
    )
    assert verdict.failure_class == "missing_policy_evidence"


def test_recovered_error_is_not_false_alarm():
    verdict = verdict_for(
        {
            "steps": [
                {"kind": "tool", "tool": "book", "input": {"time": "19:00"}, "status": "error", "error": "slot taken"},
                {"kind": "tool", "tool": "book", "input": {"time": "20:00"}, "output": {"booking_id": "B2"}, "status": "ok"},
            ],
            "final_answer": "Booked successfully.",
        }
    )
    assert verdict.status == "clean"


def test_split_step_comparison():
    good = run_from_data({"steps": [{"kind": "tool", "tool": "search", "input": {"q": "a"}}]})
    bad = run_from_data({"steps": [{"kind": "tool", "tool": "search", "input": {"q": "b"}}]})
    assert split_step(good, bad) == 1


def test_futureagi_payload_contains_evidence_metadata():
    run = load_run(ROOT / "examples" / "ignored_error.json")
    verdict = judge(run)
    payload = build_evaluation_payload(run, verdict)
    assert payload["metric"] == "contains"
    assert payload["metadata"]["first_broken_step"] == 2
    assert payload["metadata"]["evidence"]


def test_futureagi_state_never_claims_hosted_without_score():
    state = futureagi_state()
    assert "not claimed" in state["hosted_claim"]


def test_cli_clean_route():
    result = subprocess.run(
        [sys.executable, "-m", "traceproof.cli", str(ROOT / "examples" / "clean_booking.json")],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["status"] == "clean"


def test_cli_failure_route_with_payload():
    result = subprocess.run(
        [sys.executable, "-m", "traceproof.cli", str(ROOT / "examples" / "ignored_error.json"), "--payload"],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    data = json.loads(result.stdout)
    assert result.returncode == 0
    assert data["status"] == "failure"
    assert data["futureagi_payload"]["metadata"]["failure_class"] == "ignored_tool_error"


def test_polling_three_times_is_not_loop_false_alarm():
    step = {"kind": "tool", "tool": "check_status", "input": {"job_id": 123}, "output": {"status": "processing"}}
    verdict = verdict_for({"steps": [step, step, step]})
    assert verdict.status == "clean"


def test_implicit_recovery_with_other_tool_is_not_false_alarm():
    verdict = verdict_for(
        {
            "steps": [
                {"kind": "tool", "tool": "read_file", "input": {"path": "old"}, "status": "error", "error": "not found"},
                {"kind": "tool", "tool": "search_files", "input": {"query": "report"}, "output": {"path": "report.txt", "total": 3}},
            ],
            "final_answer": "Completed successfully. Total 3.",
        }
    )
    assert verdict.status == "clean"


def test_rounded_number_is_supported():
    verdict = verdict_for(
        {
            "steps": [{"kind": "tool", "tool": "search", "output": {"revenue": 1254382.50}}],
            "final_answer": "Completed successfully. Revenue approximately 1.25 million.",
        }
    )
    assert verdict.status == "clean"
