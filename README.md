# TraceProof

![TraceProof premium cover](assets/cover.webp)

TraceProof finds the first provable failure in a recorded AI agent trajectory, names the failure class, cites exact event evidence, and explains why the behaviour is a failure. Clean runs return clean. Successfully recovered runs return clean with recovered events recorded. Weak or incomplete evidence returns uncertain instead of a false alarm.

Built for Future AGI Hacks, with TrajectDB as the technical target. Organiser mail on 1 Jan 2027 extended submission to Fri 15 Jan 2027, replacing Thu 7 Jan 2027 19:29 WAT. The Spaces dashboard announcement on 1 Jan says registrations and the build phase are open until 15 January, registrations close 23:59 IST, and the project submission deadline is 15 January. The dashboard timeline shows the build phase submission window ending 15 Jan 2027 19:29 WAT, which is 23:59 IST, and that is the working cutoff used here. The announcement does not separately repeat a project cutoff time. Editing after submission is explicitly allowed, so the plan is to submit a solid version well before 15 Jan and keep improving until the deadline. Stage today is building, not submitted. The dashboard shows team EvalForge solo confirmed, track not decided yet, and no problem statement selected. The submission form track options shown are Best Agent for a Real Job, Best Agent That Remembers, Beat Our Agent, and Best Use of Future AGI. No Track 04 TrajectDB selection is shown in the dashboard, so the track selection mapping needs Sherif or organiser confirmation before submission. Every project must use Future AGI to evaluate, guard or observe its agent.

## Problem

An agent can sound fluent while the work underneath is wrong. A booking tool fails and the agent still says booked. A payment is charged twice. A refund runs before policy evidence. A final answer invents a total or booking identifier. Judges need the earliest step where the run truly broke, not the last step where damage became visible.

The challenge judges the tool on new recorded agent runs where judges know what broke. No practice runs or practice data were found in the dashboard sections checked on 1 Jan 2027, so no practice data is claimed as waiting in Spaces. The winner finds the most real failures with the fewest false alarms. Precision, recovery awareness, evidence, and uncertainty handling therefore matter as much as recall.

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

## Real Dataset Results

Measured 1 Jan 2027, rules only, labels stripped before the engine sees a run. Full tables in `docs/dataset_results.md` and `docs/trajectdb_futureagi_results.md`.

Who&When, 184 human labelled failure runs, no healthy runs: exact first step 8 of 184. Baselines: always first step 20 of 184, first error text with first step fallback 25 of 184. Hash split validation 85 runs, formerly heldout and now inspected more than once: exact 3, baselines 8 and 12. Current verdicts failure 80, uncertain 104, clean 0. Suspected step lead exact 14 of 68 uncertain leads overall and 8 of 34 on validation. Suspected step is not an accusation. The rules lose to both baselines on exact step because most Who&When failures are semantic reasoning faults with no tool trace. That weak number is the headline, not the synthetic suite below.

Healthy false alarms round 7: same 1183 tau-bench passing historical runs, current engine 20 false alarms, clean 1122, uncertain 41. By class hallucinated_fact 14, ignored_tool_error 3, silent_success_claim 2, unsafe_action 1. The round 6 line in an earlier README said 19 in one place and 20 in another. Measured round 6 was 20, and measured round 7 is also 20. Tau is development data used to fix recovery, claim linking and derived values, disclosed in the dataset doc.

TrajectDB whole dataset proof: all 184 Who&When runs loaded into local TrajectDB v1.14.2, 4092 spans sent and read back, verdicts matched file mode 184 of 184. Candidate window selection saved 33 percent of investigator window calls by proxy while keeping the labelled step visible in 31 of 38 long runs. No model was called for that proxy.

Semantic investigator: implemented with requirements, overlapping windows and a disprove pass, exact quote and broken requirement required. Real Gemini free route run on validation Who&When raised exact step from 3 to 6 of 85 with 201 calls, still below baselines 8 and 12, so the ship gate failed and the shipped route is rules only. Investigator is opt in with `--investigator`. Shadow step and disproved candidate counts are recorded so the disprove pass can be measured without extra calls. No new investigator tuning run is claimed in round 3.

Round 3 generated sets: set A separate generator, 314 cases, 145 faulty and 169 healthy. Before general rule fixes exact 24 of 145 and healthy false alarms 20 of 169. Round 6 exact 144 of 145, healthy clean 169 of 169, healthy false alarms 0, within the 5 percent A gate and above the 140 floor. Set A was inspected during fixes, so it is tuning and calibration data, not a sealed gate. Sealed set B gate scored once: exact 39 of 150, baselines first step 7 and first error 22, position groups exact 13 of 50 each, healthy false alarms 52 of 240. That gate failed the 80 percent and 1 percent false alarm targets. It is published as measured and was not tuned on. Set B was not opened or rescored in round 4. Set C and its generator were removed from the working tree in round 4, hashes recorded in benchmark/sealed_manifest.json, but they remain in public git history, so C is unscored until freeze and publicly available, not sealed. Set D was created outside the repo by a fresh session that had not read the engine or other generators, 150 cases, cases sha256 77508205b23ed91ad30f1265ef7d1dfd2372c983f14233764a8acb3cd1d17db6, unscored until freeze. TRAIL pinned archive JSON only: paired 147, annotated 143, error free 4, exact earliest span 1 of 143, any annotated span 10 of 143, baselines 0 and 0, status uncertain 147. No false alarm claim from 4 error free runs.

Typed evidence ledger: every verdict carries constraints with source text, provenance and taint for identifiers amounts and recipients, effect ledger for read and state changing calls with recovery, semantic claims split by sentence and negation, and disprover notes. Legacy deterministic detectors remain fallback until ledger detectors beat them on a sealed set. Calibration reports detector precision with Wilson 95 lower bounds and reliability buckets.

## Judge Route

The fastest route needs no account, no card, and no paid service.

```bash
git clone https://github.com/Sharif899/traceproof.git
cd traceproof
PYTHONPATH=src python3 -m traceproof.cli examples/clean_booking.json
PYTHONPATH=src python3 -m traceproof.cli examples/ignored_error.json --payload
PYTHONPATH=src python3 -m traceproof.cli examples/trajectdb_spans.json
PYTHONPATH=src python3 -m traceproof.cli --benchmark
PYTHONPATH=src python3 -m traceproof.cli --generalisation
PYTHONPATH=src python3 -m traceproof.cli --evaluate-all
PYTHONPATH=src python3 -m traceproof.cli --late-benchmark
bash scripts/trajectdb_judge.sh examples traceproof_trajectdb_results.json
PYTHONPATH=src python3 -m traceproof.cli batch examples --out traceproof_results
PYTHONPATH=src python3 -m traceproof.cli --serve --port 8765
```

Then open `http://127.0.0.1:8765`. The interface includes synthetic examples, upload, paste input, verdict, evidence, timeline, expandable tool request and response, Future AGI payload, and JSON export.

Expected example results:

1. Clean booking returns clean.
2. Ignored error returns failure at step 2 with class ignored_tool_error.
3. TrajectDB spans example returns clean.
4. Benchmark reports measured metrics on 52 synthetic development cases with labels stored separately from cases.

## Live Interface

The repository includes a light only judge interface in `web/index.html`, a Python standard library local server, and a Vercel Python function in `api/evaluate.py` backed by the same engine. GitHub Pages readiness is prepared but not deployed: `.github/workflows/pages.yml` is manual dispatch only and builds a static artifact with the judge page plus the Python engine subset, which the page runs in the browser through Pyodide so uploads stay on the device in static mode. Static mode loads pinned Pyodide v0.26.4 from jsDelivr on first use, so it needs network and CDN trust; use the local CLI for offline or private runs. Deployment state is reported only after live verification. Local route above always works from a clean clone.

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

Every verdict also includes a read only TrajectDB ATQL query suggestion using public TRAJECTORY pattern syntax. Real TrajectDB mode is proved locally with pinned TrajectDB v1.14.2: runs are ingested through `/api/v1/spans/batch`, read back through `/api/v1/traces/{trace_id}/spans`, judged from the read back spans, queried with ATQL `TRAJECTORY`, and compared with `DIFF TRAJECTORIES`. File mode remains the labelled fallback.

```bash
TRAJECTDB_API_KEYS="admin:change_me_local_only" scripts/start_trajectdb.sh
TRAJECTDB_API_KEY=change_me_local_only PYTHONPATH=src python3 -m traceproof.cli trajectdb examples
```

The start script downloads the pinned v1.14.2 Linux binary, verifies SHA256, and binds only 127.0.0.1:4318. Keys come from environment variables. Local proof on 1 Jan 2027 loaded 3 example runs, read back 10 spans, matched file mode verdicts 3 of 3, returned 1 ATQL candidate row, and returned 4 diff rows. Whole dataset proof loaded all 184 Who&When runs, 4092 spans sent and read back, verdicts matched 184 of 184.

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

CI installs agent-learning-kit 0.3.8 and runs `python tools/futureagi_ci_check.py`, which fails unless the five local trajectory metrics return numeric scores on the shipped example and the accusation gate runs with Agent Learning Kit installed. No credentials, card or hosted score are used in CI.

Future AGI also evaluates TraceProof accusations. `PYTHONPATH=src .venv/bin/python -m traceproof.futureagi_self --gate` traces each accusation as a local record and evaluates it with Agent Learning Kit local metrics. The gate accepts only an exact quote verified in the cited step. Measured on labelled proxy accusations, the gate changed nothing on realistic sources: rule accusations 28 correct steps and 0 false alarms before and after, first error baseline 7 correct and 15 false alarms before and after. It rejected 10 of 11 shifted citation stress cases. Plainly, citation discipline only. Faithfulness is diagnostic word overlap when the NLI model is absent and is not a headline.

Hosted context adherence is implemented behind an explicit flag and secure environment keys:

```bash
PYTHONPATH=src .venv/bin/python -m traceproof.cli examples/ignored_error.json --futureagi-hosted --payload
```

TraceProof never claims a hosted Future AGI score without returned results. Keys are read from environment variables only and are never committed or printed.

## Benchmark

Synthetic regression suite, lower than the real dataset results above. The synthetic development benchmark contains 52 cases: 16 clean, 28 failure, and 8 uncertain. Cases live in `benchmark/cases.jsonl`. Labels live separately in `benchmark/labels.json` and are never read by the judging engine.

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

These are development results on synthetic cases used during engineering. They are not a claim about unseen judge trajectories. Hash split gives tuning 18 cases and heldout 34 cases, both exact on this synthetic suite. Baselines on failure cases: blame first error exact step 7 of 28, always blame first step 22 of 28. Quote verified rate for predicted failures is 28 of 28. Uncertain scored as miss and as clean are both reported by the benchmark command.

Generalisation suite measured 1 Jan 2027: healthy suspicious clean 40 of 40 with false alarms 0 of 40, invariance unchanged 5 of 5, long traces correct 3 of 3 at lengths 25, 100 and 1000.

Calibration bins from the synthetic benchmark:

| Confidence range | Cases | Exact correct | Mean confidence |
| --- | ---: | ---: | ---: |
| 0.50 to 0.70 | 8 | 8 | 0.64 |
| 0.70 to 0.85 | 0 | 0 | none |
| 0.85 to 0.95 | 34 | 34 | 0.90 |
| 0.95 to 1.00 | 10 | 10 | 0.96 |

## Real Public Data

Who&When loader and scorer are included. Repository licence MIT, dataset card licence unstated, raw data not vendored. Download by script, then score locally.

```bash
scripts/download_datasets.sh
PYTHONPATH=src python3 -m traceproof.cli whowhen datasets/whowhen/Who\&When
```

Measured 1 Jan 2027 on all 184 Who&When failure runs, no clean runs: exact first step 8 of 184, baseline first error with fallback 25 of 184, baseline always first step 20 of 184, predicted failure 47, predicted uncertain 137, predicted clean 0. Heldout 85: exact 3, baselines 12 and 8. This weak real number shows deterministic rules miss semantic multi agent reasoning failures. It is published as measured.

TRAIL loader and scorer are included. The public GitHub repository is MIT with 117 GAIA and 31 SWE Bench trace files and annotations beside them. TraceProof does not commit TRAIL data. TRAIL scoring uses a fresh pinned archive in an empty quarantine directory, JSON only extraction, no upstream code executed, scorer run with python3 -I from another directory. Pinned commit 0ffbed9db859b4a66250dc783fa4dccf86869595. Archive SHA256 407364b0ea256bc3c2630deb2e53a1622fc3bf85245c56518ea4c8b273c60d85. Extracted 296 JSON files. Paired 147, annotated 143, error free 4, one annotation parse error, exact earliest span 1 of 143, any annotated span 10 of 143, baselines 0. Raw TRAIL data is not committed.

## Tests

Real test count today is 103 passed of 103 total on 2 Jan 2027, plus the 52 case benchmark. Tests cover loader shapes, leading system message numbering, clean runs, honest failure, recovery, negation, error false, read only sensitive names, ignored errors, bad arguments, wrong tool, loops, required order, state mismatch, unsupported claims, silent success, unsafe actions, policy evidence, duplicate charge, task argument mismatch, OpenAI messages, OpenTelemetry spans, secret redaction, uncertain verdicts, Future AGI payload separation, CLI routes, and benchmark metrics.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
PYTHONPATH=src .venv/bin/python -m traceproof.cli --benchmark
```

## Security

TraceProof reads local run files in the core route. It does not execute tool calls from a trace, does not store secrets, and does not send run data to a network service by default. Evidence and payloads redact secret looking keys and token patterns. File size, step count, nesting depth, request body size, and evidence length are bounded. Hosted Future AGI use requires keys supplied through environment variables by the operator.

Gemini free tier warning, checked on Google official terms 1 Jan 2027: unpaid Gemini API and AI Studio content may be used by Google to improve products and machine learning, and human reviewers may read, annotate and process input and output after disconnecting it from account, API key and project. Google warns not to submit sensitive, confidential or personal information to unpaid services. Use free tier only for public benchmark data after identifier stripping, or synthetic data. Never send client data, private code, credentials, personal data, practice data, judge data or confidential traces through a free tier key. No card is required to begin free tier, but linking billing changes data terms and can create charges, so TraceProof does not link billing.

## Disclosure

EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark, and all failure checks are new work built for this hackathon. No practice answers are hard coded.

## Limits

1. No practice runs or practice data were found in the dashboard sections checked on 1 Jan 2027. If Track 04 practice was promised, organisers need to say where the practice runs are. Practice data, if it arrives, stays local and never goes to a hosted model.
2. Hosted Future AGI Turing evaluation needs account keys and available credits. Local Agent Learning Kit evaluation is the free route.
3. Semantic failures that leave no deterministic trace can return uncertain or clean. Future AGI scores are supporting evidence, not a replacement for cited proof.
4. Synthetic benchmark accuracy will not transfer perfectly to judge runs. False alarm control is prioritised over aggressive recall.
5. Nigeria prize payout route is not yet confirmed in writing.
6. Demo video and Spaces submission remain before the deadline. Submission requires Sherif approval.

## Submission Checklist

1. Ask organisers where practice runs are if Track 04 practice was promised, since none were found in the dashboard on 1 Jan 2027.
2. If practice runs arrive, score them locally with counts only and measure precision, recall, first step accuracy, and calibration without sending practice data to any hosted model.
3. Prove Future AGI local returned scores from a clean environment.
4. Verify live interface and clean clone judge route.
5. Record demo video showing live work.
6. Second review with strongest free tools available, fix verified findings, retest.
7. Submit on Spaces well before Fri 15 Jan 2027, working cutoff 19:29 WAT from the dashboard timeline, after Sherif approval, then verify received. Editing after submission is allowed, so keep improving until the deadline.

## Licence

Apache 2.0. See `LICENSE`.


Round 5 format generator: separate synthetic tuning generator with healthy twins, 560 cases across steps, spans, events, trajectory, OpenAI messages, OpenTelemetry and TrajectDB rows. Round 4 measured exact 312 of 560, failure exact 111 of 280, healthy clean 201 of 280, healthy uncertain 64, healthy false alarms 15 of 280. Round 5 general causes only, late policy ordering, healthy payment and refund prior lookup handling, missing authorisation context as a lead, correction quantity fields, and terminal identical read loops, measured exact 454 of 560, failure exact 174 of 280, failure uncertain 5, failure clean 58, failure wrong step 43, healthy clean 280 of 280, healthy uncertain 0, healthy false alarms 0. By container exact events 69 of 80, OpenAI messages 55, OpenTelemetry 67, spans 62, steps 68, TrajectDB rows 67, trajectory 66. This is tuning data, not a sealed gate. Set B was not opened, printed, sampled, tuned on or rescored in round 5. Set C and set D remain unscored. Practice scorer `tools/practice_score.py` prints counts and generic error types only for local practice runs. No practice data was received or read in round 5. No local semantic model was available, so semantic reasoning faults remain uncertain with a suspected step lead, never a failure accusation.


## Round 6 policy labels and planted recall

Round 5 healthy format figure was inflated by wrong labels: 64 healthy runs whose task required checking policy recorded no policy check, and the engine had been relaxed to pass them. Round 6 fixes both sides. Clear policy requirement grammar, after checking policy, only if the policy allows, and check the policy then, with no recorded check before a sensitive action is now a failure. A mere policy mention is uncertain. The format generator now records the required policy check before the action in healthy twins, with an independent label validation test that does not import the engine.

Corrected format labels, same 560 synthetic tuning cases: exact 508, failure exact 228 of 280, failure clean 24, failure uncertain 2, failure wrong step 26, healthy clean 280 of 280, healthy uncertain 0, healthy false alarms 0. Failure position groups: steps 1 to 3 exact 168 of 202, steps 4 to 10 exact 60 of 78, no format failures over step 10. Old labels are reported separately above and must not be compared as if the healthy set were unchanged.

Ignored error recall: later agent messages are now scanned for outcome claims, not only the final answer, because tau style runs claim success in an intermediate turn and end with thanks or goodbye. Sentence order honest acknowledgement cancels an earlier claim, and a later success sentence can replace it. Planted fault development check `tools/tau_planted.py`, eligibility last successful state changing call carrying an identifier input value, 867 eligible passing tau runs: planted error exact step 793, status failure 824, uncertain 18, clean 25. Planted wrong identifier exact step 866, failure 866, clean 1. Hash split tuning 441 eligible, error exact 405, wrong identifier exact 440. Validation 426 eligible, error exact 388, wrong identifier exact 426. Tau was already used for development, so neither half is unseen. Claude reported a different planting denominator, 905, with error 429 and wrong identifier 808 at round 5; that script was not in the repo, so round 6 publishes its own eligibility and counts instead of claiming the same denominator.

Short identifiers use one shared definition in models.py, so R5 and R9 are identifiers in checks, claims and evidence. Closing R9 when the task says R5 fails at step 14 in the round 6 probe. Recursive identifier fields in lists and nested objects are checked against prior known identifiers.

Live page https://sharif899.github.io/traceproof/ is GitHub Pages static mode. It needs the jsDelivr CDN for Pyodide, uploads stay on the device in static mode, and the local CLI is the offline and private route. Practice runs stay local: `python3 tools/practice_score.py RUNS ANSWERS --split tuning --baselines`, share counts and generic error types only, never send practice or judge data to a hosted model, the live page or GitHub. Set C and D are scored once at freeze under docs/submission_checklist.md, with bad results published. B was not opened, sampled, tuned on or rescored in round 6.

## Round 7 first block

Round 7 first block closes six general holes. Any agent message stating a completed change needs a successful state changing call that could have made it, with offers, questions, plans and refusals excluded. A wrong target picked from a list fails when the task names one identifier, an earlier lookup returned that identifier among others, and the agent changes a different one with no user turn changing the target. Declined and failed tool results are recognised without the word Error, including ok false, status failed, status declined, status rejected, message only and string only shapes. A healthy greeting or message only task with no tools is clean, while a state change task with no call is not clean. Renaming every tool to a neutral name must not change verdicts, so state changing calls are also recognised from input and output shape. Step numbering is an explicit option. Leading system messages are context in every convention and never offset numbering. The default is exclude_task, which counts the first recorded agent step after the opening task message as step 1, matching the organiser guidance that precise step matching starts at 1. The CLI also accepts include_task and zero_based through the step numbering flag, plus a step offset flag matching the practice scorer. Verdict output shows run position, source step and span id for the finding.

Measured round 7, development data only. Tau healthy false alarms 20 of 1183, clean 1122, uncertain 41. Renamed tools false alarms 20 of 1183, clean 1068, uncertain 95, measured with `tools/tau_removed_call.py --mode renamed`. Removed call check with `tools/tau_removed_call.py --mode removed`: eligibility is a passing run with at least one successful state changing call by generic action word in the tool name, all state changing calls removed, 1052 eligible. The stated change denominator is 992 runs where agent text still states a completed change by the frozen detector in the tool. Flagged 747 of 992, which is 75.3 percent, with failure 744, uncertain 3 and clean 245. Declined result check with `--mode declined`: same 1052 eligible, last state changing call result replaced by six general declined or failed shapes without the word Error. Stated change runs flagged 940 of 992, which is 94.76 percent, with failure 854, uncertain 86 and clean 52. Planted tau faults: error exact 806 of 867, wrong identifier exact 866 of 867. Format synthetic tuning: failure exact 235 of 280, healthy clean 280 of 280, healthy false alarms 0. Set A tuning: exact 144 of 145, healthy false alarms 0 of 169. Full test suite 103 passed. Sets B, C and D were not opened, sampled, scored or tuned on in round 7. No practice data exists in the repo and none was sought. Practice data never goes to a hosted model.
