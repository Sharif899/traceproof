# TraceProof

TraceProof finds the first broken step in a recorded agent run, names the failure class, and cites the exact step evidence. Clean runs return clean. Weak evidence returns uncertain instead of a false alarm.

Built for Future AGI Hacks Track 04 Best use of TrajectDB. Submission closes Thu 7 Jan 2027 at 19:29 WAT. Stage today is building, not submitted.

## Problem

An agent can sound fluent while the work underneath is wrong. A booking tool fails, the agent still says booked. A total changes, the final answer invents a new number. A required policy check never happens, yet the run claims success. Judges need the first step where the run truly broke, not the last step where damage became visible.

## Solution

TraceProof loads a recorded run, normalises common TrajectDB and trace export shapes into one step model, runs deterministic checks first, and returns one verdict with evidence citations by step number.

Verdict statuses are clean, failure, and uncertain. Failure requires confidence at or above the threshold. Weak evidence stays uncertain, because fewest false alarms is half the Track 04 test.

## Judge Route

Clone the public repo, then run the clean and failure examples. No account, no card, and no paid service are needed for the core route.

```bash
git clone https://github.com/Sharif899/traceproof.git
cd traceproof
PYTHONPATH=src python3 -m traceproof.cli examples/clean_booking.json
PYTHONPATH=src python3 -m traceproof.cli examples/ignored_error.json --payload
PYTHONPATH=src python3 -m traceproof.cli examples/trajectdb_spans.json
```

Expected results today:

1. Clean booking returns status clean.
2. Ignored error returns status failure, first broken step 2, failure class ignored_tool_error, with step evidence.
3. TrajectDB spans example loads span shaped records and returns clean.

## Input Shapes

TraceProof accepts JSON and JSON lines. Supported containers include a top level list, and objects with steps, trajectory, spans, events, trace, records, or actions. Step fields are adapted from common names such as tool, tool_name, name, action, input, arguments, output, result, observation, status, error, attributes, trace_id, and step.

Official TrajectDB participant practice runs were not publicly linked on the official hackathon page when checked on 1 Jan 2027. The examples in this repo are synthetic practice fixtures, clearly labelled synthetic, and no practice answers are hard coded. When official practice runs are available through the participant route, the loader adapters are the integration point and the checks remain general.

## Failure Classes

1. schema_break
2. bad_argument
3. wrong_tool
4. ignored_tool_error
5. loop
6. broken_plan
7. state_mismatch
8. hallucinated_fact
9. silent_success_claim
10. unsafe_action
11. missing_policy_evidence

Every finding carries step number, confidence, reason, and quoted evidence from the run.

## Architecture

```mermaid
flowchart LR
    A[Recorded run JSON] --> B[Loader adapters]
    B --> C[Step model]
    C --> D[Deterministic checks]
    D --> E[Verdict with evidence]
    E --> F[Future AGI evaluation payload]
    E --> G[CLI judge output]
```

```mermaid
flowchart TD
    A[Findings] --> B{Strong evidence}
    B -->|Yes| C[Failure at first broken step]
    B -->|Weak only| D[Uncertain with reason]
    B -->|None| E[Clean]
```

Tradeoff: deterministic checks come before model judgement. That gives precision, repeatability, and evidence a judge can verify on unseen runs. The cost is narrower semantic coverage than a model judge. TraceProof accepts that cost today because Track 04 rewards real failures found with fewest false alarms.

## Future AGI Integration

Every submission must use Future AGI to evaluate, guard, or observe its agent. TraceProof builds a Future AGI evaluation payload for every verdict, with run id, status, first broken step, failure class, confidence, and evidence metadata.

Official Future AGI docs state local string checks through Agent Learning Kit need no credentials, while hosted Turing checks need FI_API_KEY and FI_SECRET_KEY. TraceProof includes an optional local adapter:

```bash
python3 -m pip install agent-learning-kit==0.3.8
PYTHONPATH=src python3 -m traceproof.cli examples/ignored_error.json --futureagi --payload
```

If Agent Learning Kit is not installed, the CLI reports that plainly and still returns the payload. TraceProof does not claim a hosted Future AGI run unless credentials exist and a hosted score returns. Live hosted integration remains a build step before submission, after account and key setup through the secure route.

## Tests

Real test count today is 27 passed of 27 total on 1 Jan 2027. Gemini second review found polling loop, implicit recovery, and rounded number false alarm risks. All three were verified, fixed, covered by tests, and retested. The suite covers loader shapes, clean runs, ignored errors, recovery without false alarm, bad arguments, wrong tool, loops, missing required steps, state mismatch, unsupported numbers, silent success, unsafe actions, policy evidence, split point comparison, Future AGI payload construction, and CLI routes.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
```

## Security

TraceProof reads local run files only in the core route. It does not store secrets, does not send run data to a network service by default, and does not execute tool calls from a trace. Evidence snippets are truncated in verdict output. Hosted Future AGI use requires keys supplied through environment variables by the operator, never committed to the repo.

## Disclosure

EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, and all failure checks are new work built for this hackathon. No practice answers are hard coded.

## Limits

1. Official TrajectDB practice runs and answers still need participant route access to confirm exact data shape.
2. Hosted Future AGI evaluation is not yet proved live today. Local payload construction and optional local Agent Learning Kit adapter are implemented.
3. Semantic failures that leave no deterministic trace can return uncertain or clean today. Model judgement second is planned only where rules flag or cannot settle a step.
4. Nigeria prize payout route was asked to organisers on 1 Jan 2027 and is not yet confirmed in writing.
5. Premium cover, demo video, precision and recall on official practice runs, and Spaces submission remain before the deadline.

## Build Order To Deadline

1. Confirm official TrajectDB practice data shape through participant route.
2. Measure precision and recall on practice runs and tune confidence threshold from numbers.
3. Wire hosted Future AGI evaluation with secure keys and prove a returned score.
4. Add premium 3D cover and demo video showing live work.
5. Second review with strongest free tool available, fix verified findings, retest.
6. Submit on Spaces well before Thu 7 Jan 2027 19:29 WAT after Sherif approval, then verify received.

## Licence

Apache 2.0. See repository licence file when present on GitHub.
