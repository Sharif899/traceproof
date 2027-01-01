"""Local practice scorer that prints counts and generic error types only.

Point it at a folder of recorded runs and a separate answers file. It never
prints case text, file paths or raw case ids. Misses can be listed by a
short hash of the id so a human can match them locally without the scorer
echoing practice material into logs or chat.

Default engine route is the public CLI from the README:
``python3 -m traceproof.cli <run file>``. A different engine, or a second
engine for baseline comparison, can be supplied as a command template with
a ``{path}`` placeholder. Commands run without a shell.

Answers formats accepted: a JSON object mapping id to answer, a JSON list,
JSON lines, or CSV. Answer fields may be named status or expected_status,
first_broken_step, step or expected_step, and failure_class or class.
Case files may be one JSON object per file, a JSON list of runs, or JSON
lines with one run per line, anywhere under the folder.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
STATUS_ALIASES = {"fail": "failure", "failed": "failure", "pass": "clean",
                  "passed": "clean", "ok": "clean", "success": "clean"}


def hashed_id(case_id: str) -> str:
    return hashlib.sha256(case_id.encode("utf-8")).hexdigest()[:12]


def split_bucket(case_id: str, seed: str = "traceproof", heldout_percent: int = 30) -> str:
    """Deterministic hash split. Same id and seed always land together."""
    if not 0 <= heldout_percent <= 100:
        raise ValueError("heldout_percent must be between 0 and 100")
    digest = hashlib.sha256(f"{seed}:{case_id}".encode("utf-8")).hexdigest()
    return "heldout" if int(digest[:8], 16) % 100 < heldout_percent else "tuning"


def _normalise_status(value: Any) -> str | None:
    if value is None:
        return None
    status = str(value).strip().lower()
    return STATUS_ALIASES.get(status, status) or None


def _normalise_answer(raw: dict) -> dict:
    step = None
    for key in ("first_broken_step", "expected_first_broken_step", "step", "expected_step", "broken_step"):
        if raw.get(key) is not None:
            try:
                step = int(raw[key])
            except (TypeError, ValueError):
                step = None
            break
    failure_class = None
    for key in ("failure_class", "expected_failure_class", "class", "expected_class"):
        if raw.get(key):
            failure_class = str(raw[key]).strip()
            break
    status = _normalise_status(raw.get("status", raw.get("expected_status", raw.get("verdict"))))
    if status is None and step is not None:
        status = "failure"
    return {"status": status, "step": step, "failure_class": failure_class}


def _answer_id(raw: dict) -> str | None:
    for key in ("id", "run_id", "case_id", "name", "trace_id"):
        if raw.get(key) is not None and str(raw[key]).strip():
            return str(raw[key]).strip()
    return None


def load_answers(path: str | Path) -> dict[str, dict]:
    """Load answers keyed by case id. Ids stay in memory, never printed."""
    answers_path = Path(path)
    text = answers_path.read_text(encoding="utf-8")
    answers: dict[str, dict] = {}
    if answers_path.suffix.lower() == ".csv":
        for row in csv.DictReader(text.splitlines()):
            case_id = _answer_id(row)
            if case_id:
                answers[case_id] = _normalise_answer(row)
        return answers
    stripped = text.strip()
    parsed: Any = None
    if stripped:
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            parsed = None
    if isinstance(parsed, dict):
        # Either a mapping id -> answer, or one answer object with its id.
        if _answer_id(parsed) and ("status" in parsed or "expected_status" in parsed
                                   or "first_broken_step" in parsed or "step" in parsed):
            answers[_answer_id(parsed)] = _normalise_answer(parsed)
        else:
            for case_id, raw in parsed.items():
                if isinstance(raw, dict):
                    answers[str(case_id)] = _normalise_answer(raw)
                elif isinstance(raw, (int, float)):
                    answers[str(case_id)] = _normalise_answer({"step": int(raw)})
                elif isinstance(raw, str):
                    answers[str(case_id)] = _normalise_answer({"status": raw})
        return answers
    rows = parsed if isinstance(parsed, list) else [
        json.loads(line) for line in text.splitlines() if line.strip()]
    for raw in rows:
        if isinstance(raw, dict):
            case_id = _answer_id(raw)
            if case_id:
                answers[case_id] = _normalise_answer(raw)
    return answers


def discover_cases(folder: str | Path, exclude: str | Path | None = None) -> tuple[list[dict], int]:
    """Return cases plus a duplicate id count. Case text is never printed."""
    root = Path(folder)
    excluded = Path(exclude).resolve() if exclude else None
    files = [root] if root.is_file() else sorted(
        path for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in {".json", ".jsonl"})
    cases: list[dict] = []
    seen: set[str] = set()
    duplicates = 0
    for path in files:
        if excluded and path.resolve() == excluded:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        runs: list[Any] = []
        if path.suffix.lower() == ".jsonl":
            for line in text.splitlines():
                if line.strip():
                    try:
                        runs.append(json.loads(line))
                    except json.JSONDecodeError:
                        runs.append(None)
        else:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            runs = parsed if isinstance(parsed, list) else [parsed]
        for index, run in enumerate(runs):
            if not isinstance(run, dict):
                continue
            case_id = _answer_id(run) or (path.stem if len(runs) == 1 else f"{path.stem}#{index + 1}")
            if case_id in seen:
                duplicates += 1
                continue
            seen.add(case_id)
            cases.append({"id": case_id, "data": run, "source": path,
                          "single_file": len(runs) == 1})
    return cases, duplicates


def _verdict_fields(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    status = _normalise_status(raw.get("status", raw.get("verdict")))
    if status is None:
        return None
    step = raw.get("first_broken_step", raw.get("step"))
    try:
        step = int(step) if step is not None else None
    except (TypeError, ValueError):
        step = None
    failure_class = raw.get("failure_class", raw.get("class"))
    return {"status": status, "step": step,
            "failure_class": str(failure_class) if failure_class else None}


def command_predictor(command_template: str, timeout: int = 60) -> Callable[[dict], dict | None]:
    """Predictor that runs an engine command per case, without a shell."""
    parts = shlex.split(command_template)
    if not parts:
        raise ValueError("empty engine command")
    env = dict(os.environ)
    src = ROOT / "src"
    if src.is_dir():
        env["PYTHONPATH"] = str(src) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    def predict(case: dict) -> dict | None:
        temp_path: Path | None = None
        try:
            if case.get("single_file") and case.get("source"):
                run_path = Path(case["source"])
            else:
                handle = tempfile.NamedTemporaryFile(
                    "w", suffix=".json", prefix="practice_case_", delete=False, encoding="utf-8")
                json.dump(case["data"], handle)
                handle.close()
                temp_path = Path(handle.name)
                run_path = temp_path
            argv = [part.replace("{path}", str(run_path)) for part in parts]
            if not any("{path}" in part for part in parts):
                argv.append(str(run_path))
            completed = subprocess.run(argv, capture_output=True, text=True,
                                       timeout=timeout, env=env, check=False)
            if completed.returncode != 0:
                return None
            try:
                return _verdict_fields(json.loads(completed.stdout))
            except json.JSONDecodeError:
                start = completed.stdout.find("{")
                if start < 0:
                    return None
                try:
                    return _verdict_fields(json.loads(completed.stdout[start:]))
                except json.JSONDecodeError:
                    return None
        except (OSError, subprocess.TimeoutExpired):
            return None
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    return predict


def default_predictor(timeout: int = 60, numbering: str = "exclude_task") -> Callable[[dict], dict | None]:
    return command_predictor(
        f"{shlex.quote(sys.executable)} -m traceproof.cli --step-numbering {numbering} {{path}}",
        timeout=timeout,
    )


def baseline_predictors() -> dict[str, Callable[[dict], dict]]:
    """Generic baselines from the README, computed without printing text."""

    def always_first_step(case: dict) -> dict:
        return {"status": "failure", "step": 1, "failure_class": None}

    def first_error(case: dict) -> dict:
        found: list[int] = []

        def walk(node: Any, step_hint: int | None) -> None:
            if found:
                return
            if isinstance(node, dict):
                hint = step_hint
                for key in ("step", "number", "index"):
                    if isinstance(node.get(key), int):
                        hint = node[key]
                        break
                status = str(node.get("status", "")).lower()
                if status in {"error", "failed", "failure"} or node.get("error"):
                    found.append(hint or 1)
                    return
                for value in node.values():
                    walk(value, hint)
            elif isinstance(node, list):
                for index, value in enumerate(node, start=1):
                    walk(value, step_hint if step_hint is not None else index)

        walk(case["data"], None)
        return {"status": "failure", "step": found[0] if found else 1, "failure_class": None}

    return {"always_first_step": always_first_step, "first_error": first_error}


def score(cases: list[dict], answers: dict[str, dict],
          predictor: Callable[[dict], dict | None], *,
          step_offset: int = 0, expected_step_offset: int = 0,
          split: str = "all", split_seed: str = "traceproof",
          heldout_percent: int = 30, duplicate_case_ids: int = 0,
          show_hashed_misses: bool = False) -> dict:
    """Aggregate counts only. Step offset is added to the predicted step."""
    if split not in {"all", "tuning", "heldout"}:
        raise ValueError("split must be all, tuning or heldout")
    selected = [case for case in cases
                if split == "all" or split_bucket(case["id"], split_seed, heldout_percent) == split]
    error_types: Counter = Counter()
    expected_counts: Counter = Counter()
    predicted_counts: Counter = Counter()
    matrix: Counter = Counter()
    exact_by_expected: Counter = Counter()
    hashed_misses: list[dict] = []
    scored = exact = step_compared = step_exact = class_compared = class_exact = 0
    missing_answers = 0
    case_ids = {case["id"] for case in selected}

    for case in selected:
        answer = answers.get(case["id"])
        if answer is None:
            missing_answers += 1
            error_types["missing_answer"] += 1
            continue
        scored += 1
        expected_status = answer["status"] or "unknown"
        expected_step = (answer["step"] + expected_step_offset) if answer["step"] is not None else None
        expected_counts[expected_status] += 1
        verdict = predictor(case)
        errors: list[str] = []
        if verdict is None:
            errors.append("engine_error")
            predicted_counts["engine_error"] += 1
            matrix[f"{expected_status}->engine_error"] += 1
        else:
            predicted_status = verdict["status"]
            predicted_step = (verdict["step"] + step_offset) if verdict["step"] is not None else None
            predicted_counts[predicted_status] += 1
            matrix[f"{expected_status}->{predicted_status}"] += 1
            if predicted_status != expected_status:
                errors.append("status_mismatch")
                if expected_status == "clean" and predicted_status == "failure":
                    errors.append("false_alarm")
                if expected_status == "failure" and predicted_status == "clean":
                    errors.append("missed_failure")
                if expected_status == "failure" and predicted_status == "uncertain":
                    errors.append("uncertain_on_failure")
                if expected_status == "clean" and predicted_status == "uncertain":
                    errors.append("uncertain_on_clean")
            if expected_step is not None:
                step_compared += 1
                if predicted_step is None:
                    errors.append("step_missing")
                elif predicted_step < expected_step:
                    errors.append("step_early")
                elif predicted_step > expected_step:
                    errors.append("step_late")
                else:
                    step_exact += 1
            elif predicted_step is not None and expected_status in {"clean", "uncertain"}:
                errors.append("step_spurious")
            if answer["failure_class"]:
                class_compared += 1
                if verdict["failure_class"] == answer["failure_class"]:
                    class_exact += 1
                else:
                    errors.append("class_mismatch")
        if errors:
            error_types.update(errors)
            if show_hashed_misses:
                hashed_misses.append({"id_hash": hashed_id(case["id"]),
                                      "error_types": sorted(set(errors))})
        else:
            exact += 1
            exact_by_expected[expected_status] += 1

    result = {
        "total_cases": len(selected),
        "scored": scored,
        "exact": exact,
        "exact_by_expected_status": dict(sorted(exact_by_expected.items())),
        "expected_status_counts": dict(sorted(expected_counts.items())),
        "predicted_status_counts": dict(sorted(predicted_counts.items())),
        "status_matrix": dict(sorted(matrix.items())),
        "step_compared": step_compared,
        "step_exact": step_exact,
        "class_compared": class_compared,
        "class_exact": class_exact,
        "missing_answers": missing_answers,
        "missing_cases": sum(1 for case_id in answers if case_id not in case_ids)
        if split == "all" else 0,
        "duplicate_case_ids": duplicate_case_ids,
        "split": split,
        "split_counts": dict(sorted(Counter(
            split_bucket(case["id"], split_seed, heldout_percent) for case in cases).items())),
        "error_types": dict(sorted(error_types.items())),
    }
    if show_hashed_misses:
        result["hashed_misses"] = sorted(hashed_misses, key=lambda row: row["id_hash"])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score local practice runs. Prints counts and generic error types only.")
    parser.add_argument("folder", help="folder of recorded run JSON or JSON lines files")
    parser.add_argument("answers", help="answers JSON, JSON lines or CSV file")
    parser.add_argument("--engine-command",
                        help="engine command template with {path}; default is the TraceProof CLI")
    parser.add_argument("--compare-command",
                        help="second engine command template for baseline comparison counts")
    parser.add_argument("--baselines", action="store_true",
                        help="also count always first step and first error baselines")
    parser.add_argument("--step-numbering", choices=("exclude_task", "include_task", "zero_based"),
                        default="exclude_task",
                        help="step numbering convention passed to the default engine; default exclude_task")
    parser.add_argument("--step-offset", type=int, default=0,
                        help="added to predicted first broken step before comparison")
    parser.add_argument("--expected-step-offset", type=int, default=0,
                        help="added to answer step before comparison")
    parser.add_argument("--split", choices=("all", "tuning", "heldout"), default="all")
    parser.add_argument("--split-seed", default="traceproof")
    parser.add_argument("--heldout-percent", type=int, default=30)
    parser.add_argument("--show-hashed-misses", action="store_true",
                        help="list misses by short id hash and generic error types")
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args(argv)

    try:
        answers = load_answers(args.answers)
        cases, duplicates = discover_cases(args.folder, exclude=args.answers)
    except (OSError, ValueError, json.JSONDecodeError):
        print(json.dumps({"error": "input_unavailable"}, sort_keys=True))
        return 2
    if not cases or not answers:
        print(json.dumps({"error": "no_cases_or_answers",
                          "case_count": len(cases), "answer_count": len(answers)}, sort_keys=True))
        return 2

    common = dict(step_offset=args.step_offset,
                  expected_step_offset=args.expected_step_offset,
                  split=args.split, split_seed=args.split_seed,
                  heldout_percent=args.heldout_percent,
                  duplicate_case_ids=duplicates,
                  show_hashed_misses=args.show_hashed_misses)
    predictor = (command_predictor(args.engine_command, timeout=args.timeout)
                 if args.engine_command else default_predictor(timeout=args.timeout, numbering=args.step_numbering))
    primary = score(cases, answers, predictor, **common)
    output: dict[str, Any] = {"primary": primary}
    if args.compare_command:
        compare = score(cases, answers,
                        command_predictor(args.compare_command, timeout=args.timeout), **common)
        output["compare"] = compare
        output["delta"] = {
            "exact": primary["exact"] - compare["exact"],
            "step_exact": primary["step_exact"] - compare["step_exact"],
            "error_types": {
                name: primary["error_types"].get(name, 0) - compare["error_types"].get(name, 0)
                for name in sorted(set(primary["error_types"]) | set(compare["error_types"]))
            },
        }
    if args.baselines:
        output["baselines"] = {
            name: score(cases, answers, baseline, **common)
            for name, baseline in baseline_predictors().items()
        }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
