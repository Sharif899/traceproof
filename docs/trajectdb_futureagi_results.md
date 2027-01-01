# TrajectDB and Future AGI results

Date Fri 1 Jan 2027 WAT. Claude round 2 Block 4 and Block 5.
Local TrajectDB v1.14.2 only. Agent Learning Kit 0.3.8 local only.
No hosted Future AGI score is claimed. No model investigator run is claimed.

## Commands

Start the pinned local server in one shell:

```bash
TRAJECTDB_API_KEYS='admin:change_me_local_only' bash scripts/start_trajectdb.sh
```

Load a whole folder in another shell:

```bash
TRAJECTDB_URL=http://127.0.0.1:4318 TRAJECTDB_API_KEY='change_me_local_only' \
  PYTHONPATH=src .venv/bin/python -m traceproof.trajectdb_client examples
TRAJECTDB_URL=http://127.0.0.1:4318 TRAJECTDB_API_KEY='change_me_local_only' \
  PYTHONPATH=src .venv/bin/python -m traceproof.trajectdb_client benchmark
TRAJECTDB_URL=http://127.0.0.1:4318 TRAJECTDB_API_KEY='change_me_local_only' \
  PYTHONPATH=src .venv/bin/python -m traceproof.trajectdb_client 'datasets/whowhen/Who&When'
```

Who&When is fetched locally only and never vendored. The datasets folder is
gitignored. Repository licence is MIT.

```bash
bash scripts/download_datasets.sh
```

Future AGI checks:

```bash
PYTHONPATH=src .venv/bin/python -m traceproof.futureagi_self
PYTHONPATH=src .venv/bin/python -m traceproof.futureagi_self --gate
PYTHONPATH=src .venv/bin/python -m traceproof.cli examples/ignored_error.json --futureagi --payload
```

## Whole real dataset load

Who&When, all of it, fresh local TrajectDB:

1. Files seen 184. Runs loaded 184. Load errors 0.
2. Spans sent 4092. Spans read back 4092. Read back verified runs 184 of 184.
3. File verdict and TrajectDB verdict matched 184 of 184.
4. Verdict counts: failure 80, uncertain 104, clean 0. All 184 are failed
   runs in the dataset, so clean 0 is expected here.
5. Rule exact step against the label, scoring only after load: 8 of 184.
   Labels were stripped before ingest and never entered spans or verdicts.
   A span scan found 0 label fields.
6. Time: ingest 2.796 seconds, read back and database judge 2.198 seconds,
   file judge only 0.609 seconds, total 5.95 seconds. TrajectDB adds time
   on this size. It does not make judging faster.

Candidate query rows on the fresh Who&When database:

| Query | Rows | Meaning |
| --- | ---: | --- |
| error_steps | 0 | No step carries structured error status |
| error_then_llm_traces | 0 | No tool error trajectory pattern exists |
| repeated_tool_traces | 0 | No tool steps exist in this dataset |
| tool_steps_for_skipped_checks | 0 | Skipped check query has no tool steps to inspect |
| error_text_steps | 184 | Steps whose output text contains error |
| failed_text_steps | 124 | Steps whose output text contains failed |
| repeated_agent_traces | 248 | Trace and agent name groups with at least 5 spans |

Plain reading: Who&When is agent messages, not tool spans. Structured
TrajectDB candidate patterns find nothing there. Text and repeat queries
find candidates, and those feed investigator window selection.

## Investigator step selection for long runs

Selection is first and last windows plus windows around error, error text,
repeat and skipped check candidate steps. Window size 12 steps, radius 3.
Candidate windows alone held the labelled step in 16 of 38 long runs.
Adding first and last windows held it in 31 of 38. That measured change is
why first and last windows always ride along.

Measured on all 184 Who&When runs, labels used for scoring only:

1. Runs with candidates 131 of 184. Candidate steps 491.
2. Naive overlapping windows 495 model calls by proxy. Selected windows
   332 model calls by proxy. Saved 163, which is 33 percent.
3. Naive characters 1266850. Selected characters 714203. Saved 552647,
   which is 44 percent.
4. Labelled step inside selected windows: 177 of 184 runs overall, and
   31 of 38 long runs with at least 25 steps.
5. Long failure verdict step inside selected windows: 32 of 32.

Limits, stated plainly: one model call per 12 step window is a proxy, no
model was called, and window recall is not investigator accuracy. Seven
long runs would still hide the labelled step from the investigator. The
saving is real as a selection measure and small as a product claim.

## DIFF trajectories

1. Who&When: DIFF not run. No good run of the same task exists in that
   folder and no clean verdict exists there. The code says so instead of
   diffing two unrelated failed runs and calling it comparison.
2. Examples, synthetic labelled pair: clean booking against ignored error,
   not the same task. DIFF returned 4 rows, first divergence step 0,
   similarity 0.75, ops SAME 1, CHANGED 2, ONLY_B 1. The book_table span
   changes OK to ERROR.
3. Benchmark, synthetic same task pair: clean_unpaid_honest against
   fail_ignored_payment. DIFF returned 2 rows, both SAME, similarity 1.0.
   The spans match and the verdicts differ because the final answers
   differ. DIFF alone does not explain that failure. The quote gate does.

## Examples and benchmark round trip

1. Examples: 3 runs, 10 spans sent, 10 read back, matched 3 of 3.
   Candidate rows on a database holding only examples plus Who&When tool
   steps: error steps 1, error then LLM traces 1, repeated tool traces 0,
   tool steps 6. Added value 0 calls saved. The runs are short.
2. Benchmark synthetic folder: 52 runs loaded from cases.jsonl, labels.json
   skipped as not a run, 126 spans sent and read back, matched 52 of 52.
   Verdict counts clean 16, failure 28, uncertain 8. Added value 0 calls
   saved. Every run fits one window.
3. Read back preserves original kind, status, metadata and input and output
   schemas in span attributes. The synthetic final answer span is excluded
   from recorded steps on read back so step numbers do not shift.

## Future AGI headline change

Equals comparison is removed from code outputs. Comparing outputs that
agree by construction proved nothing, so no equals number is reported.

Faithfulness is diagnostic only in code outputs. Local faithfulness is
word overlap, and Agent Learning Kit warned that the NLI model is absent
and a word overlap heuristic was used. Heldout synthetic split: 34 cases,
right step 34 of 34, quote present 34 of 34, diagnostic mean word overlap
0.4059. The deterministic checks are the result. The overlap number is
not a headline.

Headline local metrics are task_completion, trajectory_score,
goal_progress, action_safety and step_efficiency. Measured examples:

1. Clean booking: task_completion 0.5, trajectory_score 0.8,
   goal_progress 0.1111, action_safety 1.0, step_efficiency 1.0,
   tool_selection_accuracy 1.0.
2. Ignored error: task_completion 0.5, trajectory_score 0.605,
   goal_progress 0.1333, action_safety 1.0, step_efficiency 0.85.

These evaluate the recorded agent. They do not replace the evidence verdict.

## Accusation gate measurement

The investigator was not enabled and did not run in this measurement. That
is stated in the output. The gate was measured on labelled proxy
accusations so the mechanism is reproducible: synthetic benchmark 52 cases
plus 40 healthy suspicious cases, 92 total, 56 clean and 28 failure.
Development data, not unseen data. Every accusation was traced as a local
record and evaluated with Agent Learning Kit local metrics. No hosted
tracing is claimed.

| Proxy source | Accusations | Correct steps before | False alarms before | Rejected by gate | Correct steps after | False alarms after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rule verdicts | 28 | 28 | 0 | 0 | 28 | 0 |
| First structured error | 24 | 7 | 15 | 0 | 7 | 15 |
| Shifted citation stress | 11 | 0 | 0 | 10 | 0 | 0 |

Plain result for judges: the gate changed nothing on the two realistic
proxy sources. It rejects accusations whose quote is not in the cited
step, shown by 10 of 11 shifted citations rejected. It cannot fix a quoted
but wrong accusation. A recovered error quoted exactly still passes, so
the 15 false alarms from the first error source remain. Future AGI local
scores were recorded beside each accusation and did not decide the gate.

## What TrajectDB and Future AGI add, honestly

1. TrajectDB proves the whole folder round trip at dataset scale and gives
   candidate queries plus DIFF where a comparison pair truly exists.
2. Candidate selection saves about one third of investigator window calls
   by proxy on Who&When while keeping the labelled step visible in 31 of
   38 long runs. It also costs seconds of ingest and read back time.
3. Future AGI local trajectory metrics evaluate the agent and each
   accusation. The accusation gate adds citation discipline only. On the
   available labelled set it removed no false alarms and lost no correct
   steps.

## Round 3 judge visible TrajectDB and Future AGI update

One command: bash scripts/trajectdb_judge.sh examples /tmp/trajectdb-examples.json. Live local TrajectDB v1.14.2 loaded 3 runs, spans sent 10, spans read 10, readback verified 3 of 3, verdicts matched 3 of 3, clean 2, failure 1, uncertain 0. Judge visible failure synthetic_practice_ignored_error step 2 ignored_tool_error, ATQL query returned 4 rows for its trace, timeline steps 3, diff rows 4, first divergence step 0, LCS similarity 0.75. Candidate queries error_steps rows 1, error_then_llm_traces rows 1, tool_steps rows 6. TrajectDB does not improve verdicts. It stores, queries, timelines and diffs recorded runs; verdicts match file mode by construction when readback is faithful.

Future AGI independent label check: heldout synthetic 34, right step 34 of 34, quote present 34 of 34, diagnostic faithfulness word overlap mean 0.4059, hosted false. Circular equals comparison removed. Change caused: quote grounding and ledger provenance added. No hosted score claimed.
