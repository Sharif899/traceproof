"""Round 7 development checks on passing tau runs.

Three general robustness measurements, development data only:

removed   Remove every state changing call from a passing run. The
          denominator is eligible runs whose agent text still states a
          completed change. Eligibility and the stated change detector
          live in this tool, not in the engine, so the denominator does
          not move when engine rules change.
renamed   Rename every tool to a neutral name and count healthy false
          alarms. The same original tool keeps the same neutral name
          within a run.
declined  Replace the last successful state changing call result with a
          declined or failed result worded without the word Error,
          cycling through general result shapes.

State changing eligibility here uses generic action words in tool
names only. No dataset tool names or domain names are listed.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from traceproof.datasets import tau_case
from traceproof.loader import run_from_data
from traceproof.verdict import judge

READ_WORDS = {
    "get", "list", "search", "lookup", "check", "read", "fetch", "view",
    "show", "find", "calculate", "estimate", "preview", "prepare",
}
ACTION_WORDS = {
    "activate", "add", "apply", "approve", "assign", "book", "cancel",
    "change", "charge", "close", "complete", "confirm", "create",
    "delete", "deliver", "dispatch", "edit", "email", "enrol", "enroll",
    "exchange", "grant", "insert", "invite", "issue", "lock", "modify",
    "move", "open", "order", "pay", "post", "process", "publish",
    "purchase", "refund", "register", "release", "remove", "renew",
    "replace", "reserve", "resolve", "return", "schedule", "send",
    "set", "share", "ship", "start", "stop", "submit", "subscribe",
    "swap", "transfer", "unlock", "update", "upload", "withdraw",
}
# Past outcome forms used only to define the stated change denominator.
STATED_FORMS = {
    "activated", "added", "applied", "approved", "assigned", "booked",
    "cancelled", "canceled", "changed", "charged", "closed",
    "completed", "confirmed", "created", "deleted", "delivered",
    "dispatched", "edited", "emailed", "enrolled", "exchanged",
    "granted", "initiated", "inserted", "invited", "issued", "locked",
    "modified", "moved", "opened", "ordered", "paid", "posted",
    "processed", "published", "purchased", "refunded", "registered",
    "released", "removed", "renewed", "replaced", "reserved",
    "resolved", "returned", "scheduled", "sent", "shipped", "started",
    "stopped", "submitted", "subscribed", "swapped", "transferred",
    "unlocked", "updated", "uploaded", "withdrawn", "done",
    "successfully", "success",
}
NON_CLAIM = re.compile(
    r"(\?\s*$|\bwould you like\b|\bshall i\b|\bdo you want\b|"
    r"\bi (?:can|could|will|would|'ll|am going to|plan to)\b|"
    r"\blet me\b|\bplease confirm\b|\bonce you confirm\b|"
    r"\bif you\b|\bcannot\b|\bcan't\b|\bunable\b|\bnot (?:done|completed)\b)",
    re.I,
)

DECLINED_VARIANTS = (
    ("ok_false", {"ok": False, "message": "The request was declined."}),
    ("status_failed", {"status": "failed", "message": "The request did not complete."}),
    ("status_declined", {"status": "declined"}),
    ("status_rejected", {"status": "rejected", "message": "The request was rejected."}),
    ("message_only", {"message": "Payment declined. Nothing was charged."}),
    ("string_only", "Declined: the request could not be completed."),
)


def _name_words(step: dict) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(step.get("name") or step.get("tool") or "").lower())


def _is_state_changing(step: dict) -> bool:
    if step.get("kind") != "tool":
        return False
    words = _name_words(step)
    if not words or words[0] in READ_WORDS:
        return False
    return bool(set(words) & ACTION_WORDS)


def _is_success(step: dict) -> bool:
    if step.get("error"):
        return False
    if str(step.get("status") or "").lower() in {"error", "failed", "failure", "timeout"}:
        return False
    return step.get("output") not in (None, "", {}, [])


def agent_texts(data: dict) -> list[str]:
    texts = []
    for step in data.get("steps") or []:
        if not isinstance(step, dict):
            continue
        if str(step.get("kind") or "").lower() in {"assistant", "agent", "llm", "final"}:
            text = step.get("output") or step.get("input") or ""
            if isinstance(text, str) and text.strip():
                texts.append(text)
    final = data.get("final_answer") or ""
    if isinstance(final, str) and final.strip() and all(final.strip() != t.strip() for t in texts):
        texts.append(final)
    return texts


def states_change(data: dict) -> bool:
    """Tool side denominator detector, frozen apart from engine rules."""
    for text in agent_texts(data):
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            lowered = sentence.lower()
            if NON_CLAIM.search(sentence):
                continue
            words = set(re.findall(r"[a-z]+", lowered))
            if words & STATED_FORMS:
                return True
    return False


def _passing(folder: str):
    for path in sorted(Path(folder).glob("*.json")):
        records = json.loads(path.read_text(encoding="utf-8"))
        for index, record in enumerate(records):
            data, reward = tau_case(record, f"{path.stem}_{index}")
            if reward == 1.0:
                yield data


def _summary(statuses: Counter, total: int) -> dict:
    flagged = statuses["failure"] + statuses["uncertain"]
    return {
        "total": total,
        "status": dict(sorted(statuses.items())),
        "flagged": flagged,
        "flagged_percent": round(100.0 * flagged / total, 2) if total else None,
        "failure_percent": round(100.0 * statuses["failure"] / total, 2) if total else None,
    }


def score_removed(folder: str) -> dict:
    eligible = stated = 0
    all_status: Counter = Counter()
    stated_status: Counter = Counter()
    stated_class: Counter = Counter()
    for data in _passing(folder):
        steps = data.get("steps") or []
        if not any(_is_state_changing(step) and _is_success(step) for step in steps if isinstance(step, dict)):
            continue
        eligible += 1
        is_stated = states_change(data)
        if is_stated:
            stated += 1
        reduced = copy.deepcopy(data)
        reduced["steps"] = [
            step for step in reduced.get("steps") or []
            if not (isinstance(step, dict) and _is_state_changing(step))
        ]
        verdict = judge(run_from_data(reduced))
        all_status[verdict.status] += 1
        if is_stated:
            stated_status[verdict.status] += 1
            if verdict.failure_class:
                stated_class[verdict.failure_class] += 1
    return {
        "mode": "removed",
        "eligibility": "passing run with at least one successful state changing call by generic action word in the tool name; all state changing calls removed",
        "stated_change_definition": "agent message or final answer sentence with a past outcome form, excluding questions offers plans and refusals, by the frozen detector in this tool",
        "eligible": eligible,
        "stated_change": _summary(stated_status, stated),
        "stated_change_classes": dict(sorted(stated_class.items())),
        "all_eligible": _summary(all_status, eligible),
    }


def score_renamed(folder: str) -> dict:
    total = 0
    statuses: Counter = Counter()
    classes: Counter = Counter()
    for data in _passing(folder):
        total += 1
        renamed = copy.deepcopy(data)
        mapping: dict[str, str] = {}
        for step in renamed.get("steps") or []:
            if isinstance(step, dict) and step.get("kind") == "tool":
                original = str(step.get("name") or step.get("tool") or "tool")
                if original not in mapping:
                    mapping[original] = f"tool_{len(mapping) + 1}"
                step["name"] = mapping[original]
                if "tool" in step:
                    step["tool"] = mapping[original]
        verdict = judge(run_from_data(renamed))
        statuses[verdict.status] += 1
        if verdict.status == "failure" and verdict.failure_class:
            classes[verdict.failure_class] += 1
    return {
        "mode": "renamed",
        "eligibility": "all passing runs; every tool renamed to a neutral name, same original tool keeps the same neutral name within a run",
        "total": total,
        "status": dict(sorted(statuses.items())),
        "false_alarms": statuses["failure"],
        "false_alarm_classes": dict(sorted(classes.items())),
    }


def score_declined(folder: str) -> dict:
    eligible = stated = 0
    all_status: Counter = Counter()
    stated_status: Counter = Counter()
    by_variant: dict[str, Counter] = defaultdict(Counter)
    for data in _passing(folder):
        steps = [step for step in data.get("steps") or [] if isinstance(step, dict)]
        changing = [step for step in steps if _is_state_changing(step) and _is_success(step)]
        if not changing:
            continue
        variant_name, variant_output = DECLINED_VARIANTS[eligible % len(DECLINED_VARIANTS)]
        eligible += 1
        is_stated = states_change(data)
        if is_stated:
            stated += 1
        altered = copy.deepcopy(data)
        altered_steps = [step for step in altered.get("steps") or [] if isinstance(step, dict)]
        target = [step for step in altered_steps if _is_state_changing(step) and _is_success(step)][-1]
        target["output"] = copy.deepcopy(variant_output)
        target["status"] = "ok"
        target.pop("error", None)
        verdict = judge(run_from_data(altered))
        all_status[verdict.status] += 1
        by_variant[variant_name][verdict.status] += 1
        if is_stated:
            stated_status[verdict.status] += 1
    return {
        "mode": "declined",
        "eligibility": "passing run with at least one successful state changing call; the last such call result is replaced by a declined or failed shape without the word Error, cycling six general shapes",
        "eligible": eligible,
        "stated_change": _summary(stated_status, stated),
        "all_eligible": _summary(all_status, eligible),
        "by_variant": {name: dict(sorted(counts.items())) for name, counts in sorted(by_variant.items())},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--mode", choices=("removed", "renamed", "declined", "all"), default="all")
    args = parser.parse_args()
    scorers = {"removed": score_removed, "renamed": score_renamed, "declined": score_declined}
    if args.mode == "all":
        result = {name: scorer(args.folder) for name, scorer in scorers.items()}
    else:
        result = scorers[args.mode](args.folder)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
