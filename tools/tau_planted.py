"""Planted fault development check on passing tau-bench runs.

Eligibility is explicit: a passing run whose last successful state
changing tool call carries an identifier value in its input. Two faults
are planted on that same call in separate copies: the call returns an
error, or every identifier value is changed in input and output.
Reward and info are stripped by tau_case before judging. Tau was used
for development, so the hash halves are tuning and validation only,
never unseen evidence.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from traceproof.checks import _is_mutating, _is_tool_success
from traceproof.datasets import tau_case
from traceproof.loader import run_from_data
from traceproof.models import IDENTIFIER_RE
from traceproof.verdict import judge


def _identifier_values(value, key=""):
    found = []
    if isinstance(value, dict):
        for child_key, child in value.items():
            found.extend(_identifier_values(child, str(child_key)))
    elif isinstance(value, list):
        for child in value:
            found.extend(_identifier_values(child, key))
    elif isinstance(value, str) and ("id" in key.lower() or IDENTIFIER_RE.fullmatch(value.strip())):
        found.append(value)
    return found


def _changed(value: str) -> str:
    if re.search(r"\d+$", value):
        return re.sub(r"\d+$", lambda match: str(int(match.group()) + 777), value)
    return value + "_wrong"


def score(folder: str) -> dict:
    rows = []
    healthy = Counter()
    for path in sorted(Path(folder).glob("*.json")):
        records = json.loads(path.read_text(encoding="utf-8"))
        for index, record in enumerate(records):
            data, reward = tau_case(record, f"{path.stem}_{index}")
            if reward != 1.0:
                continue
            run = run_from_data(copy.deepcopy(data))
            mutating = [
                step for step in run.steps
                if step.kind == "tool" and _is_mutating(step) and _is_tool_success(step)
            ]
            if not mutating:
                continue
            last = mutating[-1]
            identifiers = sorted(set(_identifier_values(last.input)))
            if not identifiers:
                continue
            healthy[judge(run).status] += 1
            split = "tuning" if int(hashlib.sha256(
                f"{path.name}:{index}:{record.get('task_id')}".encode()
            ).hexdigest(), 16) % 2 == 0 else "validation"

            # Loader numbering drops the initial task event, so map the
            # judged step back to its raw record by tool call order.
            tool_order = [step for step in run.steps if step.kind == "tool"]
            raw_tool_indices = [
                i for i, raw in enumerate(data["steps"])
                if isinstance(raw, dict) and raw.get("kind") == "tool"
            ]
            raw_index = raw_tool_indices[tool_order.index(last)]
            error_data = copy.deepcopy(data)
            step = error_data["steps"][raw_index]
            step["status"] = "error"
            step["error"] = "Error: planted failure"
            step["output"] = "Error: planted failure"
            error_verdict = judge(run_from_data(error_data))

            wrong_data = copy.deepcopy(data)
            step = wrong_data["steps"][raw_index]
            for old in identifiers:
                new = _changed(old)
                step["input"] = json.loads(json.dumps(step["input"]).replace(old, new))
                if step.get("output") is not None:
                    step["output"] = json.loads(json.dumps(step["output"]).replace(old, new))
            wrong_verdict = judge(run_from_data(wrong_data))
            rows.append({
                "split": split,
                "step": last.number,
                "error_status": error_verdict.status,
                "error_exact": error_verdict.status == "failure" and error_verdict.first_broken_step == last.number,
                "wrong_status": wrong_verdict.status,
                "wrong_exact": wrong_verdict.status == "failure" and wrong_verdict.first_broken_step == last.number,
            })

    def summarise(selected):
        return {
            "eligible": len(selected),
            "planted_error_exact": sum(row["error_exact"] for row in selected),
            "planted_error_status": dict(Counter(row["error_status"] for row in selected)),
            "planted_wrong_id_exact": sum(row["wrong_exact"] for row in selected),
            "planted_wrong_id_status": dict(Counter(row["wrong_status"] for row in selected)),
        }

    return {
        "dataset": "tau-bench passing runs, planted faults, development only",
        "eligibility": "last successful state changing call carries an identifier input value",
        "healthy_eligible_status": dict(healthy),
        "all": summarise(rows),
        "tuning": summarise([row for row in rows if row["split"] == "tuning"]),
        "validation": summarise([row for row in rows if row["split"] == "validation"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    args = parser.parse_args()
    print(json.dumps(score(args.folder), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
