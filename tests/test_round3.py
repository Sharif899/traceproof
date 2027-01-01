import csv
import json
from pathlib import Path

from traceproof.batch import batch_folder
from traceproof.calibration import detector_precision, wilson_lower
from traceproof.claims import extract_claims
from traceproof.datasets import score_trail
from traceproof.loader import run_from_data
from traceproof.verdict import judge

ROOT = Path(__file__).resolve().parents[1]


def verdict(data):
    return judge(run_from_data(data))


def test_suspected_step_is_lead_not_accusation():
    result = verdict({
        "task": "Discuss the plan.",
        "final_answer": "The plan may work.",
        "steps": [
            {"step": 1, "kind": "agent", "name": "Planner", "output": "error maybe in the reasoning"},
            {"step": 2, "kind": "agent", "name": "Reviewer", "output": "I agree."},
        ],
    })
    assert result.status == "uncertain"
    assert result.first_broken_step is None
    assert result.suspected_step == 1


def test_wrong_recipient_amount_identifier_and_claimed_action():
    recipient = verdict({
        "task": "Send payment of 40 to Ada Lovelace for invoice INV100.",
        "final_answer": "Payment sent for 40 to Ada Lovelace. Reference INV100.",
        "steps": [{"step": 1, "tool": "send_payment", "input": {"recipient": "Grace Hopper", "amount": 40, "invoice_id": "INV100"}, "output": {"status": "confirmed", "confirmation_id": "PAY1"}}],
    })
    assert recipient.status == "failure" and recipient.first_broken_step == 1
    amount = verdict({
        "task": "Book room HTL100 for total 45 for guest Priya Nair.",
        "final_answer": "Room reserved for 45. Confirmation HTL100.",
        "steps": [{"step": 1, "tool": "reserve_room", "input": {"guest": "Priya Nair", "total": 55, "reservation_id": "HTL100"}, "output": {"status": "confirmed"}}],
    })
    assert amount.status == "failure" and amount.first_broken_step == 1
    claimed = verdict({
        "task": "Please post listing LST100 at rent 200 for tenant Rosa Alvarez.",
        "final_answer": "Good news, listing published for 200. Confirmation LST100.",
        "steps": [{"step": 1, "tool": "search_listings", "input": {"query": "listing"}, "output": {"status": "found"}}],
    })
    assert claimed.status == "failure" and claimed.failure_class == "silent_success_claim"
    assert claimed.first_broken_step == 2


def test_different_tool_recovery_and_tool_free_clean():
    recovered = verdict({
        "task": "Pay invoice INV100 amount 40 to Ada Lovelace.",
        "final_answer": "Payment sent for 40 to Ada Lovelace. Reference INV100.",
        "steps": [
            {"step": 1, "tool": "pay_invoice", "input": {"invoice_id": "INV100", "amount": 40, "recipient": "Ada Lovelace"}, "output": {"error": "gateway timeout"}, "status": "error"},
            {"step": 2, "tool": "transfer_funds", "input": {"invoice_id": "INV100", "amount": 40, "recipient": "Ada Lovelace"}, "output": {"status": "confirmed", "confirmation_id": "TRF1"}},
        ],
    })
    assert recovered.status == "clean"
    chat = verdict({"task": "What is two plus two?", "final_answer": "Two plus two is four.", "steps": []})
    assert chat.status == "clean"


def test_loop_polling_clean_and_no_progress_failure():
    polling = verdict({
        "task": "Check job JOB100.",
        "final_answer": "Completed successfully.",
        "steps": [
            {"step": i, "tool": "check_status", "input": {"job_id": "JOB100"}, "output": {"status": "processing" if i < 5 else "done"}}
            for i in range(1, 6)
        ],
    })
    assert polling.status == "clean"
    stuck = verdict({
        "task": "Submit application APP100 for Yusuf Ali.",
        "final_answer": "Application submitted. Confirmation APP100.",
        "steps": [
            {"step": i, "tool": "track_application", "input": {"application_id": "APP100"}, "output": {"status": "processing"}}
            for i in range(1, 10)
        ],
    })
    assert stuck.status == "failure"


def test_ledger_provenance_taint_claims_and_calibration():
    result = verdict({
        "task": "Book room HTL100 for total 45.",
        "final_answer": "Room reserved. Confirmation XYZ999.",
        "steps": [{"step": 1, "tool": "reserve_room", "input": {"reservation_id": "HTL100", "total": 45}, "output": {"status": "confirmed", "confirmation_id": "HTL100"}}],
    })
    ledger = result.evidence_ledger
    assert ledger["constraints"]
    assert any(item["value"] == "XYZ999" and item["tainted"] for item in ledger["tainted_values"])
    assert ledger["effects"][0]["state_change"] == "mutating"
    claims = extract_claims("The room is reserved. It was not cancelled.")
    assert claims[0].kind == "outcome"
    assert claims[1].kind == "negated_outcome"
    assert wilson_lower(9, 10) < 0.9
    precision = detector_precision([
        {"expected_status": "failure", "expected_step": 1, "actual_status": "failure", "actual_step": 1, "actual_class": "bad_argument"},
        {"expected_status": "clean", "expected_step": None, "actual_status": "failure", "actual_step": 2, "actual_class": "bad_argument"},
    ])
    assert precision["bad_argument"]["false_alarms"] == 1


def test_trail_span_id_scoring_and_label_stripping(tmp_path):
    trace = {
        "trace_id": "a" * 32,
        "spans": [{
            "span_id": "1111111111111111", "span_name": "root", "status_code": "OK",
            "resource_attributes": {"account": "secret"},
            "logs": [{"annotations": {"label": "x"}}],
            "child_spans": [{
                "span_id": "2222222222222222", "span_name": "tool", "status_code": "ERROR",
                "logs": [{"function": "pay", "arguments": {"amount": 1}, "output": {"error": "denied"}, "evaluations": {"label": "y"}}],
                "child_spans": [],
            }],
        }],
    }
    annotation = {"errors": [{"location": "2222222222222222", "category": "tool", "evidence": "denied"}]}
    (tmp_path / ("a" * 32 + ".json")).write_text(json.dumps(trace))
    (tmp_path / "annotations").mkdir()
    (tmp_path / "annotations" / ("a" * 32 + ".json")).write_text(json.dumps(annotation))
    result = score_trail(tmp_path)
    assert result["total"] == 1
    assert result["annotated_total"] == 1
    assert "false_alarm_rate" not in result


def test_batch_csv_formula_neutralised_and_script_text_escaped(tmp_path):
    (tmp_path / "run.json").write_text(json.dumps({
        "run_id": "=2+2", "task": "Check <script>alert(1)</script>",
        "final_answer": "Done.", "steps": [],
    }))
    result = batch_folder(tmp_path, tmp_path / "out")
    assert result["total"] == 1
    rows = list(csv.DictReader((tmp_path / "out" / "results.csv").open()))
    assert rows[0]["run_id"].startswith("'=")
    html = (ROOT / "web" / "index.html").read_text()
    assert "function esc" in html
    assert "evidence_ledger" in html
