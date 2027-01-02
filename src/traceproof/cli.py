"""Command line judge route for TraceProof."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .batch import batch_folder
from .datasets import score_trail, score_whowhen
from .benchmark import run_benchmark
from .evaluation import evaluate_generalisation
from .futureagi_self import evaluate_traceproof_itself
from .trajectdb_client import judge_folder_via_trajectdb
from .futureagi import (
    build_evaluation_payload,
    futureagi_state,
    run_hosted_futureagi_check,
    run_local_futureagi_check,
)
from .investigator import has_strong_proof, run_investigator
from .late_benchmark import score_late_benchmark
from .loader import load_run
from .verdict import judge


def apply_step_offset(output: dict, step_offset: int) -> dict:
    """Shift reported step numbers only. Run position, source step and
    span id stay as recorded, so the finding can always be traced back.
    """
    if step_offset:
        for key in ("first_broken_step", "split_step", "suspected_step"):
            if isinstance(output.get(key), int):
                output[key] += step_offset
        for group in ("findings", "consequences"):
            for item in output.get(group) or []:
                if isinstance(item.get("step"), int):
                    item["step"] += step_offset
                if isinstance(item.get("suspected_step"), int):
                    item["suspected_step"] += step_offset
    output["numbering_detail"] = {
        "convention": output.get("numbering") or "exclude_task",
        "default_convention": "exclude_task",
        "step_offset": step_offset,
        "run_position": output.get("run_position"),
        "source_step": output.get("source_step") or "",
        "span_id": output.get("span_id") or "",
    }
    return output


def evaluate_file(
    path: str,
    compare: str | None = None,
    numbering: str = "exclude_task",
    step_offset: int = 0,
) -> dict:
    run = load_run(path, numbering=numbering)
    comparison = load_run(compare, numbering=numbering) if compare else None
    verdict = judge(run, comparison)
    output = apply_step_offset(verdict.to_dict(), step_offset)
    output["source_shape"] = run.source_shape
    output["run"] = run.to_dict()
    output["futureagi"] = futureagi_state()
    return output


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] in {"whowhen", "trail"}:
        data_parser = argparse.ArgumentParser(prog=f"traceproof {raw_argv[0]}")
        data_parser.add_argument("folder")
        data_args = data_parser.parse_args(raw_argv[1:])
        result = score_whowhen(data_args.folder) if raw_argv[0] == "whowhen" else score_trail(data_args.folder)
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0
    if raw_argv and raw_argv[0] == "trajectdb":
        db_parser = argparse.ArgumentParser(prog="traceproof trajectdb")
        db_parser.add_argument("folder")
        db_args = db_parser.parse_args(raw_argv[1:])
        result = judge_folder_via_trajectdb(db_args.folder)
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0 if result["matched"] == result["total"] and not result["query_errors"] else 1
    if raw_argv and raw_argv[0] == "batch":
        batch_parser = argparse.ArgumentParser(prog="traceproof batch")
        batch_parser.add_argument("folder")
        batch_parser.add_argument("--out", default="traceproof_results")
        batch_parser.add_argument("--step-numbering", choices=("exclude_task", "include_task", "zero_based"), default="exclude_task", help="Step numbering convention. Leading system messages are context in every convention. Default exclude_task counts the first recorded agent step after the opening task message as step 1.")
        batch_args = batch_parser.parse_args(raw_argv[1:])
        try:
            result = batch_folder(batch_args.folder, batch_args.out, numbering=batch_args.step_numbering)
        except ValueError as exc:
            print(json.dumps({"status": "error", "reason": str(exc)}, indent=2))
            return 2
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    parser = argparse.ArgumentParser(
        prog="traceproof",
        description="Find the first broken step in a recorded agent run.",
    )
    parser.add_argument("run", nargs="?", help="JSON or JSON lines recorded agent run")
    parser.add_argument("--compare", help="Optional good run JSON for split point comparison")
    parser.add_argument("--step-numbering", choices=("exclude_task", "include_task", "zero_based"), default="exclude_task", help="Step numbering convention. Leading system messages are context in every convention. Default exclude_task counts the first recorded agent step after the opening task message as step 1. include_task counts the opening task message as step 1. zero_based counts the first recorded agent step after the opening task message as step 0.")
    parser.add_argument("--step-offset", type=int, default=0, help="Added to reported step numbers only, matching tools practice_score step offset. Run position, source step and span id are unchanged.")
    parser.add_argument(
        "--futureagi",
        action="store_true",
        help="Run local Future AGI Agent Learning Kit trajectory metrics if installed",
    )
    parser.add_argument(
        "--futureagi-hosted",
        action="store_true",
        help="Run hosted Future AGI Turing context adherence if secure keys exist",
    )
    parser.add_argument("--payload", action="store_true", help="Include Future AGI evaluation payload")
    parser.add_argument("--investigator", action="store_true", help="Opt in semantic investigator when rules have no strong proof. Needs TRACEPROOF_INVESTIGATOR provider env. Cloud providers receive run text.")
    parser.add_argument("--futureagi-self", action="store_true", help="Future AGI faithfulness of TraceProof verdicts on heldout split")
    parser.add_argument("--generalisation", action="store_true", help="Run synthetic healthy invariance and long trace suite")
    parser.add_argument("--benchmark", action="store_true", help="Run synthetic development benchmark")
    parser.add_argument("--late-benchmark", action="store_true", help="Score separate late failure generator set A, tuning data after inspection")
    parser.add_argument("--evaluate-all", action="store_true", help="One command local evaluation harness with counts and baselines")
    parser.add_argument("--sealed-benchmark", choices=["b", "c"], help="Score one sealed generated gate set once. Do not tune on it.")
    parser.add_argument("--serve", action="store_true", help="Serve the judge interface locally")
    parser.add_argument("--port", type=int, default=8765, help="Local interface port")
    args = parser.parse_args(raw_argv)

    if args.futureagi_self:
        root = Path(__file__).resolve().parents[2]
        result = evaluate_traceproof_itself(root / "benchmark" / "cases.jsonl", root / "benchmark" / "labels.json")
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0 if result.get("ran") else 1
    if args.generalisation:
        result = evaluate_generalisation()
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        ok = result["healthy_suspicious"]["false_alarms"] == 0 and result["invariance"]["unchanged"] == result["invariance"]["total"] and result["long_traces"]["correct"] == result["long_traces"]["total"]
        return 0 if ok else 1
    if args.evaluate_all:
        from .evaluate_all import evaluate_all
        print(json.dumps(evaluate_all(Path(__file__).resolve().parents[2]), indent=2, sort_keys=True, default=str))
        return 0
    if args.sealed_benchmark:
        root = Path(__file__).resolve().parents[2]
        result = score_late_benchmark(root / "benchmark" / f"sealed_{args.sealed_benchmark}_cases.jsonl", root / "benchmark" / f"sealed_{args.sealed_benchmark}_labels.json")
        result["dataset"] = f"TraceProof sealed generated gate set {args.sealed_benchmark.upper()}, synthetic, labels separate"
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if args.late_benchmark:
        root = Path(__file__).resolve().parents[2]
        result = score_late_benchmark(root / "benchmark" / "late_cases.jsonl", root / "benchmark" / "late_labels.json")
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0 if result["gate_beats_both_baselines_every_group"] and result["healthy_false_alarms"] == 0 else 1
    if args.benchmark:
        root = Path(__file__).resolve().parents[2]
        result = run_benchmark(root / "benchmark" / "cases.jsonl", root / "benchmark" / "labels.json")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if not result["misses"] else 1
    if args.serve:
        from .web import serve

        serve(port=args.port)
        return 0
    if not args.run:
        parser.error("run is required unless --benchmark or --serve is used")
    try:
        run = load_run(args.run, numbering=args.step_numbering)
        comparison = load_run(args.compare, numbering=args.step_numbering) if args.compare else None
    except (OSError, ValueError, RecursionError) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}, indent=2))
        return 2
    verdict = judge(run, comparison)
    output = apply_step_offset(verdict.to_dict(), args.step_offset)
    if args.investigator:
        outcome = run_investigator(run, verdict)
        output["investigator"] = outcome
        if outcome.get("status") == "failure" and not has_strong_proof(verdict):
            output["status"] = "failure"
            output["first_broken_step"] = outcome.get("first_broken_step")
            output["failure_class"] = outcome.get("failure_class")
            output["quote"] = outcome.get("quote")
            output["reason"] = outcome.get("reason")
            output["mode"] = "investigator"
    output["source_shape"] = run.source_shape
    output["run"] = run.to_dict()
    output["futureagi"] = futureagi_state()
    if args.payload:
        output["futureagi_payload"] = build_evaluation_payload(run, verdict)
    if args.futureagi:
        output["futureagi_local_check"] = run_local_futureagi_check(run, verdict)
    if args.futureagi_hosted:
        output["futureagi_hosted_check"] = run_hosted_futureagi_check(run, verdict)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
