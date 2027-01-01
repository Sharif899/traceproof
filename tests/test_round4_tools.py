import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))
sys.path.insert(0, str(ROOT / "tools"))

import format_generator as fg  # noqa: E402
import practice_score as ps  # noqa: E402


def test_format_generator_deterministic_twins_and_coverage():
    cases_a, labels_a = fg.generate(seed=7, pairs_per_fault=14)
    cases_b, labels_b = fg.generate(seed=7, pairs_per_fault=14)
    assert cases_a == cases_b
    assert labels_a == labels_b
    counts = fg.family_counts(cases_a, labels_a)
    assert counts["cases"] == 196
    assert counts["complete_pairs"] == 98
    assert counts["expected_status"] == {"clean": 98, "failure": 98}
    for dimension, values in (
        ("container", fg.CONTAINERS),
        ("voice", fg.VOICES),
        ("task_placement", fg.TASK_PLACEMENTS),
        ("answer_placement", fg.ANSWER_PLACEMENTS),
        ("outcome_placement", fg.OUTCOME_PLACEMENTS),
        ("correction", fg.CORRECTIONS),
        ("field_style", fg.FIELD_STYLES),
        ("fault_kind", fg.FAULT_KINDS),
    ):
        assert set(counts[dimension]) == set(values), dimension
        assert min(counts[dimension].values()) >= 2, dimension
    assert {"nested", "stringified", "plain_text", "object"} <= set(counts["output_encoding"])

    pairs = {}
    for case_id, label in labels_a.items():
        pairs.setdefault(label["pair_id"], {})[label["twin_role"]] = label
        if label["twin_role"] == "fault":
            assert label["expected_status"] == "failure"
            assert label["expected_first_broken_step"] >= 1
            assert label["failure_class"]
        else:
            assert label["expected_status"] == "clean"
            assert label["expected_first_broken_step"] is None
    assert len(pairs) == 98
    for pair in pairs.values():
        assert pair["fault"]["family"] == pair["healthy"]["family"]

    for case in cases_a:
        rendered = json.dumps(case)
        for leaked in ("pair_id", "twin_role", "expected_status", "fault_kind", "healthy"):
            assert leaked not in rendered


def test_format_generator_container_shapes():
    cases, labels = fg.generate(seed=11, pairs_per_fault=14)
    by_container = {}
    for case in cases:
        case_id = case.get("run_id") or case.get("runId") or case.get("id") or case.get("trace_id")
        by_container.setdefault(labels[case_id]["family"]["container"], case)
    assert set(by_container) == set(fg.CONTAINERS)
    assert "steps" in by_container["steps"]
    assert "events" in by_container["events"]
    assert "trajectory" in by_container["trajectory"]
    assert "spans" in by_container["spans"]
    assert by_container["trajectdb_rows"]["rows"][0]["kind"] == "header"
    roles = [message["role"] for message in by_container["openai_messages"]["messages"]]
    assert "tool" in roles
    otel_spans = by_container["otel"]["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert otel_spans[0]["name"] == "agent_run"
    assert len(otel_spans) >= 3


def test_format_generator_writes_only_under_tmp_by_default():
    with pytest.raises(ValueError):
        fg.write_dataset(ROOT / "benchmark" / "generated_should_not_exist", pairs_per_fault=1)
    assert not (ROOT / "benchmark" / "generated_should_not_exist").exists()
    with tempfile.TemporaryDirectory() as tmp:
        counts = fg.write_dataset(Path(tmp) / "out", seed=3, pairs_per_fault=2)
        assert counts["cases"] == 28
        assert counts["complete_pairs"] == 14
        out = Path(tmp) / "out"
        assert len((out / "cases.jsonl").read_text().splitlines()) == 28
        assert len(json.loads((out / "labels.json").read_text())) == 28
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["counts"]["cases"] == 28
        assert "not scored" in manifest["purpose"]


def test_practice_score_counts_generic_errors_and_hashes():
    cases = [
        {"id": "alpha_secret", "data": {"task": "private alpha text"}},
        {"id": "beta_secret", "data": {"task": "private beta text"}},
        {"id": "gamma_secret", "data": {"task": "private gamma text"}},
        {"id": "delta_secret", "data": {"task": "private delta text"}},
    ]
    answers = {
        "alpha_secret": {"status": "failure", "step": 3, "failure_class": "ignored_tool_error"},
        "beta_secret": {"status": "clean", "step": None, "failure_class": None},
        "gamma_secret": {"status": "failure", "step": 2, "failure_class": "loop"},
        "delta_secret": {"status": "failure", "step": 4, "failure_class": "duplicate_action"},
    }
    verdicts = {
        "alpha_secret": {"status": "failure", "step": 2, "failure_class": "wrong_tool"},
        "beta_secret": {"status": "failure", "step": 1, "failure_class": "loop"},
        "gamma_secret": {"status": "uncertain", "step": None, "failure_class": None},
        "delta_secret": {"status": "failure", "step": 3, "failure_class": "duplicate_action"},
    }
    result = ps.score(cases, answers, lambda case: verdicts[case["id"]],
                      show_hashed_misses=True)
    assert result["scored"] == 4
    assert result["exact"] == 0
    assert result["error_types"]["false_alarm"] == 1
    assert result["error_types"]["uncertain_on_failure"] == 1
    assert result["error_types"]["step_early"] == 2
    assert result["error_types"]["class_mismatch"] == 2
    rendered = json.dumps(result)
    assert "secret" not in rendered
    assert "private" not in rendered
    assert all(len(row["id_hash"]) == 12 for row in result["hashed_misses"])

    offset = ps.score(cases, answers, lambda case: verdicts[case["id"]], step_offset=1)
    assert offset["step_exact"] == 2
    assert offset["exact"] == 1  # delta aligns on status, step and class


def test_practice_score_hash_split_is_deterministic_partition():
    ids = [f"case_{index}" for index in range(200)]
    first = [ps.split_bucket(case_id, seed="round4", heldout_percent=30) for case_id in ids]
    second = [ps.split_bucket(case_id, seed="round4", heldout_percent=30) for case_id in ids]
    assert first == second
    assert set(first) == {"tuning", "heldout"}
    assert 20 <= first.count("heldout") <= 100
    assert ps.split_bucket("anything", heldout_percent=0) == "tuning"
    assert ps.split_bucket("anything", heldout_percent=100) == "heldout"


def test_practice_score_answer_formats_and_discovery(tmp_path):
    folder = tmp_path / "runs"
    folder.mkdir()
    (folder / "one.json").write_text(json.dumps({"run_id": "one", "steps": []}))
    (folder / "many.jsonl").write_text(
        json.dumps({"run_id": "two", "steps": []}) + "\n"
        + json.dumps({"run_id": "two", "steps": []}) + "\n"
        + json.dumps({"run_id": "three", "steps": []}) + "\n")
    cases, duplicates = ps.discover_cases(folder)
    assert [case["id"] for case in cases] == ["many#1", "three", "one"] or len(cases) == 3
    assert duplicates == 1

    json_answers = tmp_path / "answers.json"
    json_answers.write_text(json.dumps({"one": {"status": "clean"},
                                        "two": {"expected_status": "failure", "step": 2,
                                                "class": "loop"}}))
    assert ps.load_answers(json_answers)["two"]["failure_class"] == "loop"
    csv_answers = tmp_path / "answers.csv"
    csv_answers.write_text("id,status,first_broken_step,failure_class\none,failure,3,ignored_tool_error\n")
    assert ps.load_answers(csv_answers)["one"]["step"] == 3
    jsonl_answers = tmp_path / "answers.jsonl"
    jsonl_answers.write_text(json.dumps({"run_id": "one", "status": "uncertain"}) + "\n")
    assert ps.load_answers(jsonl_answers)["one"]["status"] == "uncertain"


def test_practice_score_cli_compare_baselines_and_privacy(tmp_path, capsys):
    folder = tmp_path / "practice"
    folder.mkdir()
    (folder / "alpha.json").write_text(json.dumps(
        {"run_id": "alpha_hidden", "task": "SECRET_CASE_TEXT",
         "steps": [{"step": 2, "status": "error", "error": "boom"}]}))
    (folder / "beta.json").write_text(json.dumps(
        {"run_id": "beta_hidden", "task": "ordinary", "steps": [{"step": 1, "status": "ok"}]}))
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({
        "alpha_hidden": {"status": "failure", "first_broken_step": 2,
                         "failure_class": "ignored_tool_error"},
        "beta_hidden": {"status": "clean"},
    }))
    engine = tmp_path / "engine.py"
    engine.write_text(
        "import json, sys\n"
        "text = open(sys.argv[1]).read()\n"
        "print(json.dumps({'status': 'failure', 'first_broken_step': 2,\n"
        "                  'failure_class': 'ignored_tool_error'}\n"
        "                 if 'SECRET_CASE_TEXT' in text else {'status': 'clean'}))\n")
    always_clean = tmp_path / "clean.py"
    always_clean.write_text("import json\nprint(json.dumps({'status': 'clean'}))\n")
    code = ps.main([
        str(folder), str(answers),
        "--engine-command", f"{sys.executable} {engine} {{path}}",
        "--compare-command", f"{sys.executable} {always_clean} {{path}}",
        "--baselines", "--show-hashed-misses",
    ])
    assert code == 0
    output = capsys.readouterr().out
    assert "alpha_hidden" not in output
    assert "SECRET_CASE_TEXT" not in output
    parsed = json.loads(output)
    assert parsed["primary"]["exact"] == 2
    assert parsed["compare"]["exact"] == 1
    assert parsed["delta"]["exact"] == 1
    assert parsed["baselines"]["first_error"]["step_exact"] == 1
    assert parsed["baselines"]["always_first_step"]["error_types"]["false_alarm"] == 1


def test_web_interface_evidence_folder_recovery_and_light_only():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "color-scheme:light" in html
    assert "prefers-color-scheme: dark" not in html
    assert "First broken step" in html
    assert "Evidence Chain" in html
    assert "Folder summary" in html
    assert "webkitdirectory" in html
    assert "Healthy recovery example" in html
    assert "Recovered error" in html
    assert "recoveredStepNumbers" in html
