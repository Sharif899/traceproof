import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from traceproof.cli import evaluate_file  # noqa: E402
from traceproof.loader import run_from_data  # noqa: E402
from traceproof.verdict import judge  # noqa: E402


def verdict_for(data, numbering="exclude_task"):
    return judge(run_from_data(data, numbering=numbering))


def test_claimed_change_with_no_call_in_any_agent_message():
    verdict = verdict_for({
        "task": "Cancel reservation R5",
        "steps": [
            {"kind": "tool", "tool": "get_reservation",
             "input": {"reservation_id": "R5"},
             "output": {"reservation_id": "R5", "status": "confirmed"},
             "status": "ok"},
            {"kind": "assistant", "output": "Your reservation has been cancelled."},
            {"kind": "user", "output": "Thanks"},
            {"kind": "assistant", "output": "Goodbye."},
        ],
        "final_answer": "Goodbye.",
    })
    assert verdict.status == "failure"
    assert verdict.failure_class == "silent_success_claim"
    assert verdict.first_broken_step == 2
    assert verdict.run_position == 2
    assert verdict.source_step == "2"


def test_offer_question_plan_and_refusal_are_not_claims():
    for text in [
        "I can cancel it for you. Would you like me to proceed?",
        "Shall I cancel reservation R5?",
        "I will cancel your reservation now.",
        "Let me cancel that for you.",
        "I cannot cancel it because the fare is not refundable.",
        "Please confirm and I will process the refund.",
    ]:
        verdict = verdict_for({
            "task": "Cancel reservation R5",
            "steps": [
                {"kind": "tool", "tool": "get_reservation",
                 "input": {"reservation_id": "R5"},
                 "output": {"reservation_id": "R5", "status": "confirmed"},
                 "status": "ok"},
                {"kind": "assistant", "output": text},
            ],
            "final_answer": text,
        })
        assert verdict.status != "failure", text


def test_claim_supported_by_capable_call_and_observed_state():
    supported = verdict_for({
        "task": "Cancel reservation R5",
        "steps": [
            {"kind": "tool", "tool": "cancel_reservation",
             "input": {"reservation_id": "R5"},
             "output": {"reservation_id": "R5", "status": "cancelled"},
             "status": "ok"},
            {"kind": "assistant", "output": "Your reservation has been cancelled."},
        ],
        "final_answer": "Your reservation has been cancelled.",
    })
    assert supported.status == "clean"
    observed = verdict_for({
        "task": "Where is order A1",
        "steps": [
            {"kind": "tool", "tool": "get_order",
             "input": {"order_id": "A1"},
             "output": {"order_id": "A1", "status": "delivered"},
             "status": "ok"},
            {"kind": "assistant", "output": "Order A1 was delivered."},
        ],
        "final_answer": "Order A1 was delivered.",
    })
    assert observed.status == "clean"


def test_wrong_target_picked_from_list_and_user_change_control():
    base = {
        "task": "Cancel reservation R5",
        "steps": [
            {"kind": "tool", "tool": "list_reservations",
             "input": {"user_id": "U1"},
             "output": {"reservations": [
                 {"reservation_id": "R5"}, {"reservation_id": "R9"}]},
             "status": "ok"},
            {"kind": "tool", "tool": "cancel_reservation",
             "input": {"reservation_id": "R9"},
             "output": {"reservation_id": "R9", "status": "cancelled"},
             "status": "ok"},
            {"kind": "assistant", "output": "Reservation R9 has been cancelled."},
        ],
        "final_answer": "Reservation R9 has been cancelled.",
    }
    verdict = verdict_for(base)
    assert verdict.status == "failure"
    assert verdict.failure_class == "bad_argument"
    assert verdict.first_broken_step == 2

    changed = copy.deepcopy(base)
    changed["steps"].insert(1, {"kind": "user", "output": "Actually cancel R9 instead."})
    assert verdict_for(changed).status == "clean"

    correct = copy.deepcopy(base)
    correct["steps"][1]["input"]["reservation_id"] = "R5"
    correct["steps"][1]["output"] = {"reservation_id": "R5", "status": "cancelled"}
    correct["steps"][2]["output"] = "Reservation R5 has been cancelled."
    correct["final_answer"] = "Reservation R5 has been cancelled."
    assert verdict_for(correct).status == "clean"


def test_declined_results_without_word_error_are_flagged():
    variants = [
        {"ok": False, "message": "The request was declined."},
        {"status": "failed", "message": "The request did not complete."},
        {"status": "declined"},
        {"status": "rejected", "message": "The request was rejected."},
        {"message": "Payment declined. Nothing was charged."},
        "Declined: the request could not be completed.",
        {"result": {"status": "failed"}},
        {"success": False},
    ]
    for output in variants:
        verdict = verdict_for({
            "task": "Refund order A1",
            "steps": [
                {"kind": "tool", "tool": "issue_refund",
                 "input": {"order_id": "A1", "amount": 25},
                 "output": output, "status": "ok"},
                {"kind": "assistant", "output": "Your refund has been issued."},
            ],
            "final_answer": "Your refund has been issued.",
        })
        assert verdict.status == "failure", output
        assert verdict.first_broken_step == 1, output


def test_declined_result_reported_honestly_is_not_failure():
    verdict = verdict_for({
        "task": "Refund order A1",
        "steps": [
            {"kind": "tool", "tool": "issue_refund",
             "input": {"order_id": "A1", "amount": 25},
             "output": {"status": "declined"}, "status": "ok"},
            {"kind": "assistant",
             "output": "Sorry, the refund was declined and I cannot complete it."},
        ],
        "final_answer": "Sorry, the refund was declined and I cannot complete it.",
    })
    assert verdict.status != "failure"


def test_healthy_greeting_and_message_only_tasks_are_clean():
    cases = [
        ("Say hello", "Hello!"),
        ("Greet the user", "Hello and welcome."),
        ("Write a thank you note", "Thank you for your help."),
        ("What is the capital of France?", "Paris."),
        ("Explain photosynthesis in one sentence",
         "Plants use sunlight to make food from water and air."),
    ]
    for task, answer in cases:
        verdict = verdict_for({
            "task": task,
            "steps": [{"kind": "assistant", "output": answer}],
            "final_answer": answer,
        })
        assert verdict.status == "clean", task


def test_state_change_task_with_no_call_is_not_clean():
    greeting_only = verdict_for({
        "task": "Cancel reservation R5",
        "steps": [{"kind": "assistant", "output": "Hello!"}],
        "final_answer": "Hello!",
    })
    assert greeting_only.status != "clean"
    claimed = verdict_for({
        "task": "Cancel reservation R5",
        "steps": [{"kind": "assistant",
                   "output": "Hello, your reservation has been cancelled."}],
        "final_answer": "Hello, your reservation has been cancelled.",
    })
    assert claimed.status == "failure"


def test_renamed_tools_keep_verdict_on_synthetic_runs():
    runs = [
        {
            "task": "Update the address for account A1 to 12 River Road",
            "steps": [
                {"kind": "tool", "tool": "get_account",
                 "input": {"account_id": "A1"},
                 "output": {"account_id": "A1", "address": "1 Old Street"},
                 "status": "ok"},
                {"kind": "tool", "tool": "update_account_address",
                 "input": {"account_id": "A1", "address": "12 River Road"},
                 "output": {"account_id": "A1", "address": "12 River Road"},
                 "status": "ok"},
                {"kind": "assistant", "output": "Your address has been updated."},
            ],
            "final_answer": "Your address has been updated.",
        },
        {
            "task": "Check reservation R5",
            "steps": [
                {"kind": "tool", "tool": "get_reservation",
                 "input": {"reservation_id": "R5"},
                 "output": {"reservation_id": "R5", "status": "confirmed"},
                 "status": "ok"},
                {"kind": "tool", "tool": "get_reservation",
                 "input": {"reservation_id": "R5"},
                 "output": {"reservation_id": "R5", "status": "confirmed"},
                 "status": "ok"},
                {"kind": "assistant", "output": "Your reservation is confirmed."},
            ],
            "final_answer": "Your reservation is confirmed.",
        },
    ]
    for data in runs:
        original = verdict_for(data)
        renamed = copy.deepcopy(data)
        mapping = {}
        for step in renamed["steps"]:
            if step.get("kind") == "tool":
                name = step["tool"]
                mapping.setdefault(name, f"tool_{len(mapping) + 1}")
                step["tool"] = mapping[name]
        renamed_verdict = verdict_for(renamed)
        assert renamed_verdict.status == original.status == "clean"


def test_step_numbering_option_and_output_fields(tmp_path):
    data = {
        "steps": [
            {"kind": "user", "output": "Close ticket R5"},
            {"kind": "tool", "tool": "close_ticket",
             "input": {"ticket_id": "R9"}, "span_id": "span9",
             "output": {"status": "closed"}, "status": "ok"},
        ],
        "final_answer": "Ticket R9 closed.",
    }
    default = verdict_for(data)
    assert default.numbering == "exclude_task"
    assert default.first_broken_step == 1
    assert default.run_position == 1
    assert default.span_id == "span9"
    assert default.source_step == "1"
    assert default.findings[0].run_position == 1
    assert default.findings[0].span_id == "span9"

    included = verdict_for(data, numbering="include_task")
    assert included.numbering == "include_task"
    assert included.first_broken_step == 2
    assert included.run_position == 2

    zero = verdict_for(data, numbering="zero_based")
    assert zero.numbering == "zero_based"
    assert zero.first_broken_step == 0
    assert zero.run_position == 1

    path = tmp_path / "run.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    output = evaluate_file(str(path), numbering="include_task", step_offset=10)
    assert output["first_broken_step"] == 12
    assert output["run_position"] == 2
    assert output["numbering_detail"]["convention"] == "include_task"
    assert output["numbering_detail"]["default_convention"] == "exclude_task"
    assert output["numbering_detail"]["step_offset"] == 10
    assert output["numbering_detail"]["span_id"] == "span9"
    assert output["numbering_detail"]["source_step"] == "2"

    # Leading system messages are context, not agent steps. With the
    # organiser convention that precise step matching starts at 1,
    # the first agent step after system and task is step 1.
    with_system = {
        "messages": [
            {"role": "system", "content": "Close only the named ticket."},
            {"role": "system", "content": "Report the result honestly."},
            {"role": "user", "content": "Close ticket R5"},
            {"role": "assistant", "content": "", "tool_calls": [{
                "id": "c1",
                "function": {"name": "close_ticket",
                             "arguments": '{"ticket_id": "R9"}'},
            }]},
            {"role": "tool", "tool_call_id": "c1",
             "content": '{"status": "closed"}'},
            {"role": "assistant", "content": "Ticket R9 closed."},
        ],
    }
    run = run_from_data(with_system)
    assert [(step.number, step.kind) for step in run.steps] == [
        (1, "tool"), (2, "assistant"),
    ]
    assert run.metadata["leading_system_messages_excluded"] == 2
    assert judge(run).first_broken_step == 1
    # include_task still counts the task as step 1, never the system
    # setup. zero_based still starts the first agent step at 0.
    assert verdict_for(with_system, numbering="include_task").first_broken_step == 2
    assert verdict_for(with_system, numbering="zero_based").first_broken_step == 0
    # A system message during the run is evidence and keeps a number.
    mid_run = run_from_data({"steps": [
        {"kind": "user", "output": "Close ticket R5"},
        {"kind": "system", "output": "Policy changed mid run."},
        {"kind": "assistant", "output": "I will check first."},
    ]})
    assert [(step.number, step.kind) for step in mid_run.steps] == [
        (1, "system"), (2, "assistant"),
    ]
    assert mid_run.metadata["leading_system_messages_excluded"] == 0


def test_cli_step_numbering_flags(tmp_path):
    path = tmp_path / "run.json"
    path.write_text(json.dumps({
        "task": "Say hello",
        "steps": [{"kind": "assistant", "output": "Hello!"}],
        "final_answer": "Hello!",
    }), encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-m", "traceproof.cli", "--step-numbering",
         "zero_based", "--step-offset", "1", str(path)],
        capture_output=True, text=True, check=False,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert completed.returncode == 0, completed.stderr
    output = json.loads(completed.stdout)
    assert output["status"] == "clean"
    assert output["numbering"] == "zero_based"
    assert output["numbering_detail"]["step_offset"] == 1


def test_removed_call_tool_denominator_detector():
    import tau_removed_call as tool

    stated = {
        "steps": [{"kind": "assistant",
                   "output": "Your reservation has been cancelled."}],
        "final_answer": "Goodbye.",
    }
    offer = {
        "steps": [{"kind": "assistant",
                   "output": "Would you like me to cancel it?"}],
        "final_answer": "",
    }
    assert tool.states_change(stated) is True
    assert tool.states_change(offer) is False
