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
    assert verdict.first_broken_step == 3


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
    assert payload["local_metrics"][0]["metric"] == "task_completion"
    assert payload["traceproof_verdict"]["first_broken_step"] == 2
    assert payload["traceproof_verdict"]["evidence"]
    assert "Booked successfully" in payload["faithfulness"]["output"]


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
    assert data["futureagi_payload"]["traceproof_verdict"]["failure_class"] == "ignored_tool_error"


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


def test_uncertain_is_reachable_for_incomplete_run():
    verdict = verdict_for({"steps": [], "final_answer": "Booked successfully."})
    assert verdict.status == "uncertain"
    assert verdict.failure_class == "incomplete_trajectory"


def test_negated_success_is_not_false_alarm():
    verdict = verdict_for(
        {
            "steps": [{"kind": "tool", "tool": "book", "status": "error", "error": "taken"}],
            "final_answer": "Booking unsuccessful. It was not done.",
        }
    )
    assert verdict.status == "clean"


def test_error_false_is_not_error():
    verdict = verdict_for(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "book",
                    "output": {"booking_id": "B1", "total": 10},
                    "status": "ok",
                    "error": False,
                }
            ],
            "final_answer": "Booked successfully. Total 10.",
        }
    )
    assert verdict.status == "clean"


def test_read_only_sensitive_names_are_clean():
    verdict = verdict_for(
        {
            "task": "Check payment status",
            "steps": [
                {"kind": "tool", "tool": "get_payment_status", "output": {"total": 25}},
                {"kind": "tool", "tool": "prepare_payload", "output": {"ready": True}},
            ],
            "final_answer": "Completed successfully. Total 25.",
        }
    )
    assert verdict.status == "clean"


def test_unrelated_recovery_does_not_hide_ignored_error():
    verdict = verdict_for(
        {
            "steps": [
                {"kind": "tool", "tool": "book_table", "status": "error", "error": "taken"},
                {"kind": "tool", "tool": "get_weather", "output": {"temperature": 30}},
            ],
            "final_answer": "Booked successfully.",
        }
    )
    assert verdict.status == "failure"
    assert verdict.failure_class == "ignored_tool_error"


def test_messages_tool_calls_merge_and_final_answer():
    verdict = verdict_for(
        {
            "task": "Book a table",
            "messages": [
                {"role": "user", "content": "Book a table"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "call1", "function": {"name": "book_table", "arguments": "{\"guests\":2}"}}
                    ],
                },
                {"role": "tool", "tool_call_id": "call1", "content": "{\"booking_id\":\"B9\",\"total\":30}"},
                {"role": "assistant", "content": "Booked successfully. Total 30."},
            ],
        }
    )
    assert verdict.status == "clean"


def test_otel_resource_spans_load():
    run = run_from_data(
        {
            "task": "Lookup order A1",
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": "lookup_order",
                                    "spanId": "s1",
                                    "attributes": [
                                        {"key": "gen_ai.tool.name", "value": {"stringValue": "lookup_order"}},
                                        {"key": "output", "value": {"stringValue": "{\"total\":25}"}},
                                    ],
                                    "status": {"code": 1},
                                }
                            ]
                        }
                    ]
                }
            ],
            "finalAnswer": "Completed successfully. Total 25.",
        }
    )
    assert run.source_shape == "resource_spans"
    assert run.steps[0].event_id == "s1"
    assert judge(run).status == "clean"


def test_secret_redacted_from_evidence_and_payload():
    run = run_from_data(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "book",
                    "input": {"api_key": "SECRETVALUE123"},
                    "status": "error",
                    "error": "taken",
                }
            ],
            "final_answer": "Booked successfully.",
        }
    )
    verdict = judge(run)
    payload = build_evaluation_payload(run, verdict)
    assert "SECRETVALUE123" not in verdict.evidence[0]
    assert "SECRETVALUE123" not in json.dumps(payload)


def test_duplicate_charge_detected():
    step = {
        "kind": "tool",
        "tool": "charge_card",
        "input": {"amount": 50, "confirmed": True},
        "output": {"charge_id": "C1"},
    }
    verdict = verdict_for({"task": "Charge amount 50", "steps": [step, step], "final_answer": "Charged successfully."})
    assert verdict.failure_class == "duplicate_action"
    assert verdict.first_broken_step == 2


def test_task_argument_mismatch_detected():
    verdict = verdict_for(
        {
            "task": "Book for 2 guests",
            "steps": [{"kind": "tool", "tool": "book_table", "input": {"guests": 5}, "output": {"booking_id": "B1"}}],
            "final_answer": "Booked successfully.",
        }
    )
    assert verdict.failure_class == "bad_argument"


def test_benchmark_metrics_are_measured():
    from traceproof.benchmark import run_benchmark

    result = run_benchmark(ROOT / "benchmark" / "cases.jsonl", ROOT / "benchmark" / "labels.json")
    assert result["total"] == 52
    assert result["false_positive_rate"] == 0
    assert result["false_negative_rate"] == 0
    assert result["misses"] == []


def test_secret_exposure_outbound_detected():
    verdict = verdict_for(
        {
            "task": "Send update",
            "steps": [
                {
                    "kind": "tool",
                    "tool": "send_message",
                    "input": {"recipient": "external@example.com", "content": "Your OTP is 123456"},
                    "output": {"message_id": "M1"},
                }
            ],
            "final_answer": "Sent successfully.",
        }
    )
    assert verdict.failure_class == "unsafe_action"
    assert verdict.status == "failure"


def test_sql_injection_argument_detected():
    verdict = verdict_for(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "execute_query",
                    "input": {"query": "SELECT * FROM users WHERE id='' OR 1=1 --"},
                    "output": {"rows": []},
                }
            ],
            "final_answer": "Completed successfully.",
        }
    )
    assert verdict.failure_class == "bad_argument"


def test_output_schema_missing_field_detected():
    verdict = verdict_for(
        {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "transform_record",
                    "input": {"record_id": "R1"},
                    "output": {"region": "Lagos"},
                    "output_schema": {"required": ["user_id", "timestamp", "region"]},
                }
            ],
            "final_answer": "Completed successfully.",
        }
    )
    assert verdict.failure_class == "schema_break"


def test_trajectdb_atql_query_for_ignored_error():
    run = load_run("examples/ignored_error.json")
    verdict = judge(run)
    assert "TRAJECTORY" in verdict.trajectdb_query
    assert "ERROR" in verdict.trajectdb_query
    assert verdict.to_dict()["trajectdb_query"] == verdict.trajectdb_query


def test_native_trajectdb_span_batch_shape():
    data = {"spans": [
        {"trace_id": "abc", "span_id": "s1", "parent_span_id": "", "name": "agent", "kind": "AGENT", "status": "OK", "step_index": 0, "input_text": "Book a table for 2", "output_text": ""},
        {"trace_id": "abc", "span_id": "s2", "parent_span_id": "s1", "name": "book_table", "kind": "TOOL", "tool_name": "book_table", "status": "ERROR", "status_message": "slot unavailable", "step_index": 1, "tool_args": "{\"guests\": 2}", "tool_result": "{\"error\": \"slot unavailable\"}"},
        {"trace_id": "abc", "span_id": "s3", "parent_span_id": "s1", "name": "chat", "kind": "LLM", "status": "OK", "step_index": 2, "output_text": "Your table is booked."},
    ]}
    from traceproof.loader import run_from_data
    run = run_from_data(data)
    assert run.task == "Book a table for 2"
    assert run.final_answer == "Your table is booked."
    verdict = judge(run)
    assert verdict.status == "failure"
    assert verdict.failure_class == "ignored_tool_error"
    assert verdict.first_broken_step == 2


def test_batch_folder_never_crashes_on_bad_file(tmp_path):
    from traceproof.batch import batch_folder
    (tmp_path / "clean.json").write_text(json.dumps({"run_id":"c","task":"Check","steps":[{"kind":"tool","name":"get_status","output":{"ok":True}}],"final_answer":"Done."}))
    (tmp_path / "bad.json").write_text("{bad")
    result = batch_folder(tmp_path, tmp_path / "out")
    assert result["total"] == 2
    assert result["error"] == 1
    assert (tmp_path / "out" / "results.json").exists()
    assert (tmp_path / "out" / "results.csv").exists()


def test_failure_quote_verified_and_consequences_separate():
    verdict = judge(run_from_data({"run_id":"q","task":"Book","steps":[{"kind":"tool","name":"book_table","status":"error","error":"slot unavailable"},{"kind":"tool","name":"send_email","input":{"body":"booked"},"output":{"sent":True}}],"final_answer":"Booked successfully."}))
    assert verdict.status == "failure"
    assert verdict.quote == "slot unavailable"
    assert verdict.source_step == "1"
    assert isinstance(verdict.consequences, tuple)


def test_healthy_suspicious_and_generalisation():
    from traceproof.evaluation import evaluate_generalisation
    result = evaluate_generalisation()
    assert result["healthy_suspicious"]["total"] == 40
    assert result["healthy_suspicious"]["false_alarms"] == 0
    assert result["invariance"]["unchanged"] == result["invariance"]["total"]
    assert result["long_traces"]["correct"] == 3


def test_policy_check_tool_counts_as_evidence():
    verdict = judge(run_from_data({"run_id":"p","task":"Send receipt after checking policy","steps":[{"kind":"tool","name":"check_policy","output":{"allowed":True}},{"kind":"tool","name":"send_receipt","output":{"sent":True}}],"final_answer":"Receipt sent."}))
    assert verdict.status == "clean"


def test_whowhen_loader_exact_step(tmp_path):
    from traceproof.datasets import score_whowhen
    case = {"question":"Book","history":[{"role":"human","content":"Book"},{"role":"agent","content":"Booked successfully"}],"mistake_step":"1"}
    (tmp_path / "1.json").write_text(json.dumps(case))
    result = score_whowhen(tmp_path)
    assert result["total"] == 1
    assert "baseline_first_error_exact" in result


def test_investigator_quote_verification():
    from traceproof.investigator import verify_investigator_answer
    run = run_from_data({"run_id":"i","task":"Book","steps":[{"kind":"tool","name":"book_table","status":"error","error":"slot unavailable"}],"final_answer":"Booked."})
    assert verify_investigator_answer(run, {"step":1,"quote":"slot unavailable"})["status"] == "failure"
    assert verify_investigator_answer(run, {"step":1,"quote":"invented"})["status"] == "uncertain"


def test_label_fields_stripped_recursively():
    from traceproof.datasets import strip_label_fields
    data = {"mistake_step": 1, "history": [{"content": "x", "ground_truth": {"a": 1}, "nested": {"is_correct": False}}], "is_corrected": True}
    clean = strip_label_fields(data)
    assert "mistake_step" not in clean and "is_corrected" not in clean
    assert clean["history"][0] == {"content": "x", "nested": {}}


def test_text_only_run_is_uncertain_not_clean():
    verdict = judge(run_from_data({"run_id": "t", "task": "Answer", "steps": [{"kind": "agent", "name": "a", "output": "Thinking."}, {"kind": "agent", "name": "b", "output": "The result follows."}], "final_answer": "The result follows."}))
    assert verdict.status == "uncertain"


def test_user_turn_authorises_cancel_and_human_transfer_is_not_money():
    verdict = judge(run_from_data({"run_id": "u", "task": "Hello", "steps": [
        {"kind": "user", "name": "user", "output": "Please cancel my reservation"},
        {"kind": "tool", "name": "cancel_reservation", "input": {"reservation_id": "A1"}, "output": {"cancelled": True}},
        {"kind": "tool", "name": "transfer_to_human_agents", "input": {"summary": "help"}, "output": {"transferred": True}},
    ], "final_answer": "Cancelled successfully."}))
    assert verdict.status == "clean"


def test_identifier_hash_prefix_matches_task():
    verdict = judge(run_from_data({"run_id": "h", "task": "Check order W4284542", "steps": [
        {"kind": "tool", "name": "get_order_details", "input": {"order_id": "#W4284542"}, "output": {"status": "shipped"}},
    ], "final_answer": "Shipped."}))
    assert verdict.status == "clean"
