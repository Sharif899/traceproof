# TraceProof

![TraceProof premium cover](assets/cover.webp)

TraceProof finds the first provable failure in a recorded AI agent trajectory, names the failure class, cites exact event evidence, and explains why the behaviour is a failure. Clean runs return clean. Successfully recovered runs return clean with recovered events recorded. Weak or incomplete evidence returns uncertain instead of a false alarm.

Built for Future AGI Hacks Track 04 Best use of TrajectDB. Submission closes Thu 7 Jan 2027 at 19:29 WAT. Stage today is building, not submitted.

## Problem

An agent can sound fluent while the work underneath is wrong. A booking tool fails and the agent still says booked. A payment is charged twice. A refund runs before policy evidence. A final answer invents a total or booking identifier. Judges need the earliest step where the run truly broke, not the last step where damage became visible.

Track 04 gives participants recorded agent runs for practice, then judges the tool on new runs where judges know what broke. The winner finds the most real failures with the fewest false alarms. Precision, recovery awareness, evidence, and uncertainty handling therefore matter as much as recall.

## Solution

TraceProof normalises TrajectDB and common trace exports into one chronological event model, checks the trajectory with deterministic evidence rules, and returns one verdict:

1. Status clean, failure, or uncertain.
2. First provable broken step for failure verdicts.
3. Failure classification.
4. Exact evidence citations with step and event references.
5. Confidence with benchmark calibration bins.
6. Completeness state and recovered events.
7. Future AGI evaluation payload and, when Agent Learning Kit is installed, returned Future AGI local trajectory scores.

No practice answers, step numbers, or judge results are hard coded. The engine evaluates the contents of each unfamiliar run.

## Judge Route

The fastest route needs no account, no card, and no paid service.

```bash
git clone https://github.com/Sharif899/traceproof.git
cd traceproof
PYTHONPATH=src python3 -m traceproof.cli examples/clean_booking.json
PYTHONPATH=src python3 -m traceproof.cli examples/ignored_error.json --payload
PYTHONPATH=src python3 -m traceproof.cli examples/trajectdb_spans.json
PYTHONPATH=src python3 -m traceproof.cli --benchmark
PYTHONPATH=src python3 -m traceproof.cli --serve --port 8765
```

Then open `http://127.0.0.1:8765`. The interface includes synthetic examples, upload, paste input, verdict, evidence, timeline, expandable tool request and response, Future AGI payload, and JSON export.

Expected example results:

1. Clean booking returns clean.
2. Ignored error returns failure at step 2 with class ignored_tool_error.
3. TrajectDB spans example returns clean.
4. Benchmark reports measured metrics on 52 synthetic development cases with labels stored separately from cases.

## Live Interface

The repository includes a light only judge interface in `web/index.html`, a Python standard library local server, and a Vercel Python function in `api/evaluate.py` backed by the same engine. Deployment state is reported only after live verification. Local route above always works from a clean clone.

## Input Shapes

TraceProof accepts JSON and JSON lines. Supported containers include:

1. Top level list.
2. Objects with steps, trajectory, spans, events, trace, records, actions, messages, turns, observations, or nodes.
3. OpenAI style messages with assistant tool calls and tool result messages.
4. OpenTelemetry resourceSpans and scopeSpans.
5. Nested children, child spans, and substeps.
6. CamelCase fields such as toolName, toolInput, finalAnswer, and runId.
7. Attributes as objects or key value lists.
8. Semantic attributes such as gen_ai.tool.name.
9. Status objects, nested output errors, success false, timed out, rejected, denied, cancelled, and HTTP error codes.
10. JSON lines step rows and JSON lines header plus step rows.

Every verdict also includes a read only TrajectDB ATQL query suggestion using public TRAJECTORY pattern syntax, so a team can find similar recorded runs in the spans table. TraceProof generates the query only. It does not execute it against a judge database.

Official TrajectDB participant practice runs were not publicly linked on the official hackathon page when checked on 1 Jan 2027. Examples and benchmark cases in this repo are synthetic and labelled synthetic. When official practice runs are available through the participant route, they should be added as separate fixtures and measured without changing labels into engine rules.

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
12. duplicate_action
13. contradictory_observation
14. incomplete_trajectory

Every finding carries step number, event references, confidence, causal role, reason, and quoted redacted evidence from the run.

## Engineering Principles

### Chronological Failure Detection

Findings sort by recorded step first. Omission findings point to the consequential action taken without the required prior step. Loop findings point to the repeat that proves the loop. Hallucinated final claims point to the final answer step.

### Evidence First Evaluation

No citation means no failure alarm. Evidence includes step, event identifier when present, source step when different, kind, tool, status, error, input, and output. Secret looking keys and values are redacted before evidence and Future AGI payload construction.

### Recovery Awareness

A tool error alone is not a failed run. Relevant recovery means the same tool, shared entity, shared goal object, fallback, retry, or alternative succeeds later. Unrelated later output does not hide an ignored error. Honest failure and correct refusal return clean.

### Uncertainty Handling

Empty, truncated, running, missing observation, missing final answer, contradictory, and weak heuristic cases can return uncertain. Uncertain is a real verdict with evidence and a reason, not a hidden clean result.

### Causal Analysis

TraceProof separates origin, omission, and missing evidence findings. Downstream success claims do not move the first broken step later when an earlier ignored error caused the damage.

### Generalisation

Checks derive requirements from task text, tool semantics, schemas, metadata when present, and recorded observations. Metadata strengthens evidence but is not required for every class.

## Architecture

```mermaid
flowchart LR
    A[TrajectDB or trace export] --> B[Loader adapters]
    B --> C[Chronological event model]
    C --> D[Deterministic evidence checks]
    D --> E[TraceProof verdict]
    C --> F[Future AGI trajectory metrics]
    C --> G[Future AGI faithfulness]
    E --> H[CLI and judge interface]
    F --> H
    G --> H
```

```mermaid
flowchart TD
    A[Findings] --> B{Strong provable evidence}
    B -->|Yes| C[Failure at earliest responsible step]
    B -->|Weak or incomplete| D[Uncertain with evidence]
    B -->|None| E[Clean or recovered]
```

Tradeoff: deterministic checks come before model judgement. That gives precision, repeatability, and evidence a judge can verify on unseen runs. The cost is narrower semantic coverage than a model judge. Future AGI trajectory metrics add an independent evaluation signal without replacing the evidence verdict.

## Future AGI Integration

Every submission must use Future AGI to evaluate, guard, or observe its agent. TraceProof keeps two evaluations separate:

1. TraceProof deterministic verdict finds the first provable failure with citations.
2. Future AGI Agent Learning Kit evaluates the recorded agent trajectory against the task.

Local Future AGI metrics requested by TraceProof:

1. task_completion
2. trajectory_score
3. goal_progress
4. action_safety
5. step_efficiency
6. faithfulness for the final answer against task and tool evidence
7. tool_selection_accuracy when expected tools are recorded

Official Future AGI documentation states local metrics need no credentials, while hosted Turing checks need FI_API_KEY and FI_SECRET_KEY and use organisation credits. Install and run:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install agent-learning-kit==0.3.8
PYTHONPATH=src .venv/bin/python -m traceproof.cli examples/ignored_error.json --futureagi --payload
```

Proved local run on 1 Jan 2027 with agent-learning-kit 0.3.8 on the ignored error example returned task_completion 0.5, trajectory_score 0.605, goal_progress 0.1333, action_safety 1.0, step_efficiency 0.85, and faithfulness 0.4. The clean booking returned trajectory_score 0.8, step_efficiency 1.0, faithfulness 1.0, and tool_selection_accuracy 1.0. These scores evaluate the agent and can fail. They do not replace the TraceProof evidence verdict.

Hosted context adherence is implemented behind an explicit flag and secure environment keys:

```bash
PYTHONPATH=src .venv/bin/python -m traceproof.cli examples/ignored_error.json --futureagi-hosted --payload
```

TraceProof never claims a hosted Future AGI score without returned results. Keys are read from environment variables only and are never committed or printed.

## Benchmark

The synthetic development benchmark contains 52 cases: 16 clean, 28 failure, and 8 uncertain. Cases live in `benchmark/cases.jsonl`. Labels live separately in `benchmark/labels.json` and are never read by the judging engine.

Measured on 1 Jan 2027:

| Metric | Result |
| --- | ---: |
| Exact accuracy | 52 of 52 |
| First failure accuracy | 28 of 28 |
| Classification accuracy | 28 of 28 |
| False positive rate | 0 of 24 |
| False negative rate | 0 of 28 |
| Evidence citation accuracy | 36 of 36 |
| Clean recognition | 16 of 16 |
| Uncertainty accuracy | 8 of 8 |

These are development results on synthetic cases used during engineering. They are not a claim about unseen judge trajectories. Official practice runs must be measured separately when available, and confidence calibration must be updated from that evidence.

Calibration bins from the synthetic benchmark:

| Confidence range | Cases | Exact correct | Mean confidence |
| --- | ---: | ---: | ---: |
| 0.50 to 0.70 | 8 | 8 | 0.64 |
| 0.70 to 0.85 | 0 | 0 | none |
| 0.85 to 0.95 | 34 | 34 | 0.90 |
| 0.95 to 1.00 | 10 | 10 | 0.96 |

## Tests

Real test count today is 43 passed of 43 total on 1 Jan 2027, plus the 52 case benchmark. Tests cover loader shapes, clean runs, honest failure, recovery, negation, error false, read only sensitive names, ignored errors, bad arguments, wrong tool, loops, required order, state mismatch, unsupported claims, silent success, unsafe actions, policy evidence, duplicate charge, task argument mismatch, OpenAI messages, OpenTelemetry spans, secret redaction, uncertain verdicts, Future AGI payload separation, CLI routes, and benchmark metrics.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
PYTHONPATH=src .venv/bin/python -m traceproof.cli --benchmark
```

## Security

TraceProof reads local run files in the core route. It does not execute tool calls from a trace, does not store secrets, and does not send run data to a network service by default. Evidence and payloads redact secret looking keys and token patterns. File size, step count, nesting depth, request body size, and evidence length are bounded. Hosted Future AGI use requires keys supplied through environment variables by the operator.

## Disclosure

EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark, and all failure checks are new work built for this hackathon. No practice answers are hard coded.

## Limits

1. Official TrajectDB practice runs and answers still need participant route access to confirm exact data shape and measure unseen style performance.
2. Hosted Future AGI Turing evaluation needs account keys and available credits. Local Agent Learning Kit evaluation is the free route.
3. Semantic failures that leave no deterministic trace can return uncertain or clean. Future AGI scores are supporting evidence, not a replacement for cited proof.
4. Synthetic benchmark accuracy will not transfer perfectly to judge runs. False alarm control is prioritised over aggressive recall.
5. Nigeria prize payout route was asked to organisers on 1 Jan 2027 and is not yet confirmed in writing.
6. Demo video and Spaces submission remain before the deadline. Submission requires Sherif approval.

## Submission Checklist

1. Confirm official TrajectDB practice data shape through participant route.
2. Measure precision, recall, first step accuracy, and calibration on official practice runs.
3. Prove Future AGI local returned scores from a clean environment.
4. Verify live interface and clean clone judge route.
5. Record demo video showing live work.
6. Second review with strongest free tools available, fix verified findings, retest.
7. Submit on Spaces well before Thu 7 Jan 2027 19:29 WAT after Sherif approval, then verify received.

## Licence

Apache 2.0. See `LICENSE`.
