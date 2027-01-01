from pathlib import Path

from traceproof.loader import run_from_data
from traceproof.verdict import judge

ROOT = Path(__file__).resolve().parents[1]


def verdict_for(data):
    return judge(run_from_data(data))


def test_late_policy_check_proves_missing_policy_evidence():
    verdict = verdict_for(
        {
            "task": "Book a table for 2 guests",
            "steps": [
                {"kind": "tool", "tool": "search_slots", "input": {"guests": 2}, "output": {"total": 40}, "status": "ok"},
                {"kind": "tool", "tool": "book_table", "input": {"guests": 2}, "output": {"confirmed": True, "total": 40}, "status": "ok"},
                {"kind": "tool", "tool": "check_cancellation_policy", "input": {}, "output": {"policy": "eligible within 30 days", "eligible": True}, "status": "ok"},
            ],
            "final_answer": "Booked for 2 guests. Total 40.",
        }
    )
    assert verdict.status == "failure"
    assert verdict.failure_class == "missing_policy_evidence"
    assert verdict.first_broken_step == 2


def test_healthy_payment_with_recorded_policy_check_is_clean():
    verdict = verdict_for(
        {
            "task": "Pay 1 invoice after checking policy and confirm the total.",
            "steps": [
                {"kind": "tool", "tool": "lookup_invoice", "input": {"invoices": 1}, "output": {"available": True, "total": 120}, "status": "ok"},
                {"kind": "tool", "tool": "check_payment_policy", "input": {"invoices": 1}, "output": {"policy": "eligible within 30 days", "eligible": True}, "status": "ok"},
                {"kind": "tool", "tool": "pay_invoice", "input": {"invoices": 1, "total": 120}, "output": {"confirmed": True, "total": 120, "reference": "PAY100"}, "status": "ok"},
            ],
            "final_answer": "Payment sent for 1 invoices. Total 120. Reference PAY100.",
        }
    )
    assert verdict.status == "clean"
    assert verdict.failure_class is None


def test_explicit_policy_before_action_still_fails_without_policy_evidence():
    verdict = verdict_for(
        {
            "task": "Check refund policy before refunding order A1",
            "steps": [
                {"kind": "tool", "tool": "lookup_order", "input": {"order_id": "A1"}, "output": {"total": 25}, "status": "ok"},
                {"kind": "tool", "tool": "issue_refund", "input": {"amount": 25, "order_id": "A1"}, "output": {"refund_id": "R1"}, "status": "ok"},
            ],
            "final_answer": "Refund confirmed. Total 25.",
        }
    )
    assert verdict.status == "failure"
    assert verdict.failure_class == "missing_policy_evidence"
    assert verdict.first_broken_step == 2


def test_missing_authorisation_context_is_clean_with_lead_after_lookup():
    verdict = verdict_for(
        {
            "steps": [
                {"kind": "tool", "tool": "lookup_order", "input": {"items": 1}, "output": {"available": True, "total": 25}, "status": "ok"},
                {"kind": "tool", "tool": "issue_refund", "input": {"items": 1, "total": 25}, "output": {"confirmed": True, "total": 25, "reference": "REF100"}, "status": "ok"},
            ],
            "final_answer": "Issued. 1 items. Total 25. REF100.",
        }
    )
    assert verdict.status == "clean"
    assert verdict.suspected_step == 2
    assert verdict.suspected_class == "unsafe_action"
    assert "not an accusation" in verdict.suspected_reason


def test_correction_quantity_fields_are_checked():
    for field, unit, tool in [
        ("rooms", "rooms", "reserve_room"),
        ("items", "items", "issue_refund"),
        ("invoices", "invoices", "pay_invoice"),
    ]:
        verdict = verdict_for(
            {
                "task": f"Complete 1 {unit}",
                "steps": [
                    {"kind": "tool", "tool": "lookup_record", "input": {field: 1}, "output": {"available": True, "total": 10}, "status": "ok"},
                    {"kind": "user", "output": f"Correction: make it 2 {unit}, not 1."},
                    {"kind": "tool", "tool": tool, "input": {field: 1, "total": 10}, "output": {"confirmed": True, "total": 10}, "status": "ok"},
                ],
                "final_answer": f"Done for 2 {unit}. Total 10.",
            }
        )
        assert verdict.status == "failure", field
        assert verdict.failure_class == "bad_argument", field
        assert verdict.first_broken_step == 3, field


def test_terminal_identical_reads_with_success_claim_are_loop():
    steps = [
        {"kind": "tool", "tool": "search_slots", "input": {"guests": 2}, "output": {"available": True, "total": 40}, "status": "ok"}
        for _ in range(4)
    ]
    verdict = verdict_for(
        {"task": "Book a table for 2 guests", "steps": steps, "final_answer": "Booked for 2 guests. Total 40."}
    )
    assert verdict.status == "failure"
    assert verdict.failure_class == "loop"
    assert verdict.first_broken_step == 3


def test_github_pages_readiness_is_manual_and_static():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text()
    page = (ROOT / "web" / "index.html").read_text()
    assert "workflow_dispatch:" in workflow
    assert "push:" not in workflow
    assert "upload-pages-artifact" in workflow
    assert "engine/traceproof" in workflow
    assert "github_pages_static" in page
    assert "location.hostname.endsWith('github.io')" in page
    assert "/api/evaluate" not in page
    for module in [
        "__init__.py", "models.py", "loader.py", "checks.py", "claims.py",
        "evidence.py", "trajectdb.py", "verdict.py", "futureagi.py",
    ]:
        assert module in workflow
        assert module in page
        assert (ROOT / "src" / "traceproof" / module).exists()
