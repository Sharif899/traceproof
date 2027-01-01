# Claude Brief For TraceProof

Claude, please review this hackathon project and give me a full prompt I can give my engineering agent to build the best competitive version. Do not give generic advice. Give the exact prompt, then a short list of risks in your own prompt.

## Mission

TraceProof evaluates recorded AI agent trajectories, finds the earliest provable failure, classifies it, cites exact evidence, gives confidence and explanation, returns clean when no failure is proved, and returns uncertain when evidence is insufficient. It must not invent failures, assume success, or flag an agent merely because a tool returned an error and then recovered.

## Hackathon

Future AGI Hacks, Track 04 Best use of TrajectDB. Track prize USD 500, overall prizes also available. Submission closes Thu 7 Jan 2027 at 19:29 WAT. Stage is building, not submitted. Every submission must use Future AGI to evaluate, guard or observe its agent, with a public repository judges run on unseen tests. Hard coded answers mean disqualification. Work built before 15 Dec 2026 must be disclosed. Nigeria payout is unproved.

Judges for Track 04 give recorded agent runs and practice answers, then new unseen runs where they know what broke. Winner finds most real failures with fewest false alarms. So precision, first broken step, classification, evidence and clean recognition matter more than a pretty demo alone.

Repo: https://github.com/Sharif899/traceproof

Important repo state: public repo currently has the Day 1 core version, 16 files, 27 tests, CI green. Upgraded version is built locally and not yet pushed because GitHub App access does not include the new repo. Browser upload or repository selection is still needed. Do not assume the public repo already shows the upgraded code.

## What has been done so far

Phase 1 audit of actual code found the first version was promising but not competitive. Main defects were dead uncertain verdict, substring false alarms such as unsuccessful and unpaid, error false treated as error, read only sensitive tool names flagged unsafe, unrelated later output counted as recovery, hallucinated number support excluding task and inputs, empty runs returning clean, required order unchecked, argument values not compared with task, duplicate charges undetected, final answer in last assistant step ignored, nested errors missed, status variants missed, secret leakage risk in evidence, tautological Future AGI contains check, no benchmark, no licence, no judge interface.

Upgraded local build now includes:

1. Loader for JSON, JSON lines, top level lists, steps, trajectory, spans, events, trace, records, actions, messages, turns, observations, nodes, OpenAI style messages with tool calls merged by tool call id, OpenTelemetry resourceSpans and scopeSpans, nested children, camelCase fields, attributes as objects or key value lists, semantic attributes, status objects, nested output errors, success false, ok false, timed out, rejected, denied, cancelled, HTTP error codes, error false and no error normalised, JSON string tool inputs, final answer from last assistant step, task from first user step, chronological numbering with source step and event id preserved, timestamp ordering, BOM JSON, size limit 20 MB, step limit 50000, nesting depth guard, JSONL header plus step rows.
2. Failure classes: schema break, bad argument, wrong tool, ignored tool error, loop, broken plan, state mismatch, hallucinated fact, silent success claim, unsafe action, missing policy evidence, duplicate action, contradictory observation, incomplete trajectory.
3. Word boundary and negation aware success, honest failure and refusal detection. Relevant recovery only. Recovered errors recorded. Uncertain reachable. Completeness state. Causal attribution for omission, loop threshold, hallucinated claim, state mismatch and required order. Same step causal priority. Task derived requirements for policy, check before action, guest count, date, amount, identifier and email mismatch. Required tools order. Duplicate successful sensitive action. Contradictory observations. Partial completion. Unsafe token detection with read only suppression. Secret exposure outbound. SQL injection argument patterns. Invalid port. Output schema required fields. Hallucinated number support from task, tool inputs and successful tool outputs, excluding model outputs, with derived sums, differences, counts and rounding. Evidence redaction.
4. TrajectDB ATQL read only query suggestion in every verdict, using public TRAJECTORY pattern syntax over spans. Query is generated only, never executed against a judge database.
5. Future AGI local Agent Learning Kit integration proved locally with agent learning kit 0.3.8. Metrics: task completion, trajectory score, goal progress, action safety, step efficiency, faithfulness, and tool selection accuracy when expected tools are recorded. Ignored error example returned task completion 0.5, trajectory score 0.605, goal progress 0.1333, action safety 1.0, step efficiency 0.85, faithfulness 0.4. Clean booking returned task completion 0.5, trajectory score 0.8, goal progress 0.1111, action safety 1.0, step efficiency 1.0, faithfulness 1.0, tool selection accuracy 1.0. These scores evaluate the agent and can fail. They do not replace TraceProof evidence verdict. Faithfulness uses word overlap heuristic because NLI model is not in base install. Hosted Future AGI adapter exists behind a flag and needs secure keys. Hosted score is not proved. No card, no paid plan.
6. Synthetic development benchmark: 52 cases, 16 clean, 28 failure, 8 uncertain. Labels separate from cases and never read by judging engine. Measured exact accuracy 52 of 52, first failure accuracy 28 of 28, classification accuracy 28 of 28, false positive rate 0 of 24, false negative rate 0 of 28, precision 1.0, recall 1.0, evidence citation accuracy 36 of 36, clean recognition 16 of 16, uncertainty accuracy 8 of 8. Calibration bins: 0.50 to 0.70 had 8 cases all exact mean confidence 0.64, 0.85 to 0.95 had 34 cases all exact mean 0.9012, 0.95 to 1.00 had 10 cases all exact mean 0.958. These are synthetic development results used during engineering, not a claim about unseen judge trajectories.
7. Tests: 43 passed of 43 total locally, plus 52 case benchmark.
8. Light only judge interface: synthetic example selection, upload JSON or JSONL, paste input, evaluate, verdict, confidence, first broken step, class, completeness, counts, evidence, findings, timeline with first broken step highlighted, expandable tool request and response, Future AGI payload details, export JSON report. Local server verified. Live deployment not yet done because Vercel scope needs reauthentication.
9. Premium 3D cover generated and visually checked. README full detail. Licence Apache 2.0. Submission checklist written.
10. Second reviews: Gemini and Groq reviewed upgraded code. Verified useful findings were fixed and test covered. Codex and Copilot review of upgraded version not completed. Do not claim they ran.

## Limits and blockers

1. Official TrajectDB participant practice runs and exact export shape still unconfirmed. Public TrajectDB is open source Rust database with spans table, ATQL trajectory pattern matching, OTLP, Postgres and ClickHouse wire protocols, SHOW TREE, SHOW TIMELINE and REPLAY. Participant practice data was not publicly linked on official page when checked. Examples and benchmark are synthetic and labelled synthetic.
2. Upgraded local code not yet public on GitHub. Push route blocked by GitHub App repository access.
3. Live interface not yet deployed. Vercel connector returned scope reauthentication required.
4. Hosted Future AGI score not proved. Local scores proved.
5. Demo video not recorded.
6. Clean clone test of upgraded public repo not done because upgraded code is not public yet.
7. Nigeria payout unproved, organiser reply awaited.
8. Confidence is hand set and only calibrated on synthetic development benchmark.
9. Deterministic rules may miss semantic failures that need model judgement, such as subtle wrong reasoning, wrong recipient with plausible name, or policy interpretation without explicit metadata.
10. No submission yet. Sherif approval required before submitting.

## Rules for your prompt

Free tiers only. No card. No paid plan. No mocks presented as real. No hard coded answers. No secrets in chat. No hyphens, dashes or em dashes in user visible headings or copy where possible. Light only interface. Premium 3D cover. README full detail. Second review with strongest free tools, verify flags, fix real findings, retest. Verify GitHub live directly. Disclosure: EvalForge existed before 15 Dec 2026 and informed evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark and failure checks are new work for this hackathon.

## What I need from you

Give one full prompt for my engineering agent to build the best competitive version before Thu 7 Jan 2027 19:29 WAT. The prompt must cover audit, TrajectDB ingestion, first failure engine, false alarm control, recovery, uncertainty, causal attribution, Future AGI genuine integration, benchmark design without hard coding, interface, deployment, GitHub push verification, demo video, submission checklist, and exact proof report format. Include priority order by judging impact, stop conditions, and what not to claim.
