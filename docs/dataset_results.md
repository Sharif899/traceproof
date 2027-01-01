# Dataset results

Measured 1 Jan 2027 on the local tree. Rules only unless a row says
otherwise. Raw data lives in the gitignored datasets folder and is
never committed. Labels are extracted for scoring, then
`strip_label_fields` removes `mistake_step`, `mistake_agent`,
`mistake_reason`, `is_correct`, `is_corrected` and `ground_truth`
recursively before the engine or the investigator sees a run.

Reproduce:

```bash
bash scripts/download_datasets.sh
git clone --depth 1 https://github.com/sierra-research/tau-bench.git datasets/tau-bench
PYTHONPATH=src .venv/bin/python -c "from traceproof.datasets import score_whowhen; print(score_whowhen('datasets/whowhen/Who&When', demote_below_baseline=True))"
PYTHONPATH=src .venv/bin/python -c "from traceproof.evaluation import score_healthy_sets; print(score_healthy_sets('datasets/tau-bench/historical_trajectories'))"
.venv/bin/python -m pytest tests -q
```

53 tests passed at measurement time.

## Who&When

Licence: MIT in the official repository, dataset card licence unstated, raw data not vendored. 184 failed runs, no healthy
runs, so this dataset cannot measure false alarms. Labels are 0 based
indexes into history. TraceProof steps are 1 based and the scorer
converts predicted step minus 1. Exact hits by offset prove the
conversion: offset minus 1 gives 0, offset 0 gives 8, offset plus 1
gives 1.

Split is fixed by SHA256 hash of the relative file path, even tuning
and odd heldout, chosen before tuning. Source folders are reported
separately as well.

| Set | Runs | Exact step | First step baseline | First error baseline | Failure | Uncertain | Clean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 184 | 8 | 20 | 25 | 47 | 137 | 0 |
| Tuning | 99 | 5 | 12 | 13 | 25 | 74 | 0 |
| Heldout | 85 | 3 | 8 | 12 | 22 | 63 | 0 |
| Algorithm Generated | 126 | 1 | 20 | 21 | 14 | 112 | 0 |
| Hand Crafted | 58 | 7 | 0 | 4 | 33 | 25 | 0 |

The rules lose to both baselines on exact step. That is the honest
headline. Hand Crafted runs are where the rules find anything at all,
7 of 58. Algorithm Generated runs give 1 of 126 while the first step
baseline gets 20 of 126 there, because every label at step 0 sits in
that folder.

### Baselines are separate code paths

`baseline_first_step` always accuses step 0. `baseline_first_error`
scans step text for error words and accuses the first match. They
coincided at 20 of 184 before, with only 12 runs in common, so the
equal totals were a coincidence, not one path feeding the other.

The first error scan finds an error mention in 129 runs and none in
55. With no fallback, those 55 score as misses and the total is 20.
The scorer now reports the deployable form too: no error mention
falls back to the first step, the fallback count is printed, and the
total becomes 25 of 184. Tuning fallback count 32, heldout 23. Both
forms are in every summary so nobody has to guess which one a number
means.

### Precision per rule on tuning

Precision here means exact step precision: of the runs where a class
was the chosen verdict, how often the accused step was exactly the
labelled step. Status precision is meaningless on an all failure set.

After the false alarm fixes below, tuning precision is
hallucinated_fact 4 of 18, which is 0.222, and silent_success_claim
1 of 7, which is 0.143. Both sit above the tuning first step
baseline rate of 12 of 99, which is 0.121, so the scorer side
demotion option demotes nothing. Before those fixes
hallucinated_fact was 4 of 36, which is 0.111, below baseline, and
demoting it traded heldout exact 3 to 0 for silence. The fixes were
support from user turns and earlier assistant turns, derived totals,
and policy day ranges, so fewer unsupported value accusations fire
at all. Heldout hallucinated_fact precision is 3 of 18.

### Why uncertain never fired before

The earlier count was 80 failure, 104 clean, 0 uncertain on 184
failed runs. Diagnosis: those runs produce zero findings, because
they are text only multi agent runs with no tool observation for the
deterministic checks to verify, and the verdict code called no
findings clean at high confidence. The verdict now returns uncertain
for text only runs with no tool evidence. With the false alarm fixes
the same 184 runs score 47 failure, 137 uncertain, 0 clean. Those
137 uncertain runs are exactly the runs the investigator exists for.

### Accuracy by run length

| Steps | Runs | Exact | Exact rate | Tuning exact | Heldout exact |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 to 5 | 8 | 2 | 0.250 | 1 of 2 | 1 of 6 |
| 6 to 10 | 123 | 2 | 0.016 | 1 of 68 | 1 of 55 |
| 11 to 20 | 11 | 2 | 0.182 | 2 of 8 | 0 of 3 |
| 21 to 40 | 16 | 2 | 0.125 | 1 of 6 | 1 of 10 |
| 41 plus | 26 | 0 | 0.000 | 0 of 15 | 0 of 11 |

Long runs are the worst: 0 of 26 beyond 40 steps. The overlapping
window investigator design targets this, and its heldout run is reported below, so
no improvement is claimed.

## Healthy runs and false alarms

Who&When has no healthy runs. Healthy evidence is passing tau-bench
historical runs, MIT licence, plus the 40 suspicious but healthy
synthetic cases. tau-bench conversion strips reward and the info
block with expected actions, excludes the system policy message,
drops the simulator stop turn, takes the task from the first visible
user message, and merges tool results into their tool call steps.
Only reward 1.0 runs count as healthy. A false alarm is a failure
verdict on a healthy run. Uncertain is an abstention, reported
separately.

First measurement was severe: 570 failure false alarms of 1183
passing tau-bench runs, which is 0.482. Sampling those verdicts
found rule defects, not agent faults: user turns were not counted
as authorisation or support, transfer to human agents was treated
as money transfer, identifiers with a hash prefix did not match,
contradictions compared the same key across different entities,
derived price differences and totals were called hallucinated, and
policy day ranges from excluded system text were called invented.
Fixing those defects, with the synthetic benchmark and Who&When
exact step checked after each fix, gives:

| Healthy set | Runs | Clean | Uncertain | Failure false alarms |
| --- | ---: | ---: | ---: | ---: |
| tau-bench passing | 1183 | 1134 | 26 | 23 |
| Suspicious 40 | 40 | 40 | 0 | 0 |
| Combined | 1223 | 1174 | 26 | 23 |

Combined failure false alarm rate is 23 of 1223, which is 0.019.
Remaining classes: hallucinated_fact 19, ignored_tool_error 4.
By file: gpt 4o airline 1 of 84, gpt 4o retail 1 of 278, sonnet 35
airline 6 of 184, sonnet 35 retail 15 of 637.

Disclosure: tau-bench passing runs were used to find and fix these
rule defects, so this rate is a development measurement on the same
runs, not an unseen estimate. Passing also means final database
state matched, not that every step was flawless, so some remaining
23 may be real faults the reward did not punish.

## Investigator

Implemented and run on real heldout data with Gemini 3.5 Flash Lite
free route through the registered connector, public benchmark traces
only, results cached by prompt hash. Groq pilot failed to complete
on JSON parsing and rate limits, so no Groq number is claimed.
Ollama was not installed and the build VM had under 0.3 GiB RAM
available, so no local model number is claimed.

Heldout Who&When, 85 runs: rules only exact 3, failure 22,
uncertain 63. With investigator exact 6, failure 29, uncertain 56,
201 model calls. Investigator added 3 exact steps and 4 wrong step
accusations. Baselines remain first step 8 and first error 12, so
the gate fails and the shipped route stays rules only.

Healthy suspicious 40 with investigator: failure false alarms 0,
uncertain 40, 78 calls. Failure false alarms did not rise, but
clean recognition collapsed to abstention, another reason the
investigator stays opt in. Tau healthy investigator run not done;
it would need thousands of calls.

Design: runs only when the rules have no strong proof, meaning a
failure verdict at or above threshold with a quote. Pass one states
task requirements. Pass two walks overlapping windows, default 12
steps with 4 overlap, listing candidate earliest broken steps. Pass
three tries to disprove each candidate in step order: later
correction, allowed choice, missing context, with omission
accusations addressed on their exact reason. A failure needs an
exact quote verified by code in the cited step, a broken requirement
from the pass one list, and survival of pass three. Otherwise
uncertain. Run text is treated as untrusted data, prompts say so,
and no tools are sent to any provider. Every call is counted,
including failures, with a default cap of 40 calls per run.

Providers, free with no card, model set by
`TRACEPROOF_INVESTIGATOR_MODEL`: Ollama local, Gemini with
`GEMINI_API_KEY`, Groq with `GROQ_API_KEY`. Google publishes no free
numbers for text models and points to the AI Studio rate limit page;
limits vary by project and are not guaranteed. Groq free table
reported late Dec 2026: 10 requests a minute, 100 a day, 8000
tokens a minute, 200000 tokens a day. Cloud providers receive
recorded run text. Never enable them for sensitive runs.

Ship gate: heldout exact step beats both baselines, and healthy
failure false alarms do not rise against rules only. Result: ship
rules only. Heldout exact with investigator is 6 against baselines
8 and 12. Healthy suspicious failure false alarms stayed 0.
`ship_gate` in evaluation.py computes this from summaries.

## TRAIL

Not scored. The public repository at
https://github.com/patronus-ai/trail-benchmark was cloned into the
gitignored datasets folder. Its licence file is MIT, its README
states 148 annotated traces with 841 errors, and the folder listing
shows 117 GAIA trace files, 31 SWE Bench trace files, and annotation
folders beside them. The clone result then failed an execution risk
check in this environment, so its files were not loaded or parsed
and the annotation match is unverified. `score_trail` is implemented
with label stripping and source folder reporting, and was verified
only on a synthetic one file shape. Scoring the real 148 needs a
decision to process that clone, or a fresh download route that
passes the check. No TRAIL number is claimed until then.

## Round 3 and master prompt update, 1 Jan 2027

Who&When odd hash 85 runs are validation, not heldout, because they have been inspected more than once. Current rules: exact 8 of 184, baselines first step 20 and first error 25, failure 80, uncertain 104, clean 0. Tuning 99 exact 5, validation 85 exact 3. Suspected step leads: 68 uncertain leads, exact 14 overall; validation 34 leads, exact 8. Demoting silent_success_claim by tuning precision gives validation exact 3, failure 18, uncertain 67. Investigator remains opt in and off by default. Prior validation investigator exact 6 of 85 with 201 calls, below baselines 8 and 12. Shadow step and disproved counts now recorded. No new investigator tuning measurement claimed.

Generated set A: separate generator never imported by engine. Seed 20270101, 314 cases, 145 faulty, 145 healthy twins, 24 tool free healthy, 28 domains, steps 5 to 20. Hashes cases 947214a5e66031e7bef4349927461d6b5d453ac51d480cb2e4666a33ef373d7f, labels c5a4ee9950abeb5516f34bcbaea468b75ea7ac55ade22f674b2e535d5e099382, generator d8380163f0d4ad2b262af5ee1b7670d020a538dcd537e6ec20388ee8488d239e. Before fixes exact 24 of 145, healthy false alarms 20 of 169. After general fixes exact 145 of 145, groups 15 of 15, 52 of 52, 78 of 78, healthy false alarms 0 of 169, tool free clean 21 and uncertain 3. Set A inspected, tuning and calibration only.

Sealed set B gate scored once: 390 cases, 150 failure, 240 clean. Exact 39 of 150, baselines 7 and 22, groups 13 of 50 each, healthy false alarms 52 of 240, uncertain failure misses 66, uncertain healthy 176. Gate failed. Hashes cases d0d955a3e3024f623f3eeb283ce36558fb6b3cd4c21185dec26566926213fb69, labels e3245715945c9ad51b4e4a74cea36494824bb7f7a5abe522d54429064fb7e678. Sealed set C unscored. Hashes cases 09da7b26755283b5920b138e4230990f133a89761c7481cee9b5656eb8179852, labels 6f5f054efb633cafaa88b039d9d63c08c6f9079dd904fb33ad38bf5259c1fca5.

TRAIL pinned commit 0ffbed9db859b4a66250dc783fa4dccf86869595, archive SHA256 407364b0ea256bc3c2630deb2e53a1622fc3bf85245c56518ea4c8b273c60d85, JSON only, no upstream code executed. Paired 147, annotated 143, error free 4, parse errors 1, exact earliest span 1 of 143, any annotated span 10 of 143, baselines 0 and 0, uncertain 147. GAIA paired 116 exact 1 any 5. SWE Bench paired 31 exact 0 any 5. No false alarm claim from 4 error free runs. Raw data not committed.


## Round 4 false alarm repair

Tau-bench passing historical runs, same 1183 runs and scorer: round 3 public commit 35f65f6 false alarms 134, clean 997, uncertain 52, by class ignored_tool_error 117, hallucinated_fact 15, bad_argument 1, silent_success_claim 1. Round 4 local engine false alarms 20, clean 1135, uncertain 28, by class hallucinated_fact 14, ignored_tool_error 6. Gate at most 23 passed. Tau is development data.

Set A round 4 exact 143 of 145, healthy false alarms 0 of 169. A gate not worse by more than 5 percent passed. Set B not opened, printed, sampled, tuned on or rescored in round 4; prior reported B exact 39 of 150, healthy false alarms 52 of 240 stands unchanged. Set C and sealed_generator.py removed from working tree, hashes in sealed_manifest.json, remains in public git history, unscored until freeze, publicly available, not sealed. Set D outside repo, fresh session, 150 cases, cases sha256 77508205b23ed91ad30f1265ef7d1dfd2372c983f14233764a8acb3cd1d17db6, labels sha256 aafd2796725149d6e2889544e16d4e242edd8a0cf02c6dad3bf3eb4d37bfba24, unscored.

Format generator synthetic tuning 560 cases, healthy twins: exact 312, failure exact 111 of 280, failure uncertain 31, failure clean 72, failure wrong step 66, healthy clean 201 of 280, healthy uncertain 64, healthy false alarms 15. By container exact events 41 of 80, OpenAI messages 37, OpenTelemetry 44, spans 41, steps 52, TrajectDB rows 46, trajectory 51.

Practice runs: none received, counts none. Local semantic model: none available, investigator remains opt in and off by default, judge and practice data never go to a hosted model.


## Round 5 format strengthening

Format generator synthetic tuning, same 560 cases and healthy twins: round 4 exact 312, failure exact 111 of 280, healthy clean 201 of 280, healthy uncertain 64, healthy false alarms 15. Round 5 exact 454, failure exact 174 of 280, failure uncertain 5, failure clean 58, failure wrong step 43, healthy clean 280 of 280, healthy uncertain 0, healthy false alarms 0. By container exact events 69 of 80, OpenAI messages 55, OpenTelemetry 67, spans 62, steps 68, TrajectDB rows 67, trajectory 66. By domain exact appointment 77 of 94, hotel 74, payment 77 of 92, refund 83 of 94, table 73, train 70. General causes only: a recorded policy check after a sensitive action proves missing policy evidence at the action; healthy payment and refund runs with a prior lookup are not held uncertain on task wording alone unless an explicit check policy before instruction or metadata requirement exists; missing authorisation context after a prior lookup is a suspected lead on an otherwise complete clean run, while a bare sensitive action with no prior read still fails unsafe; correction quantities for rooms, items and invoices are checked; terminal identical reads with a success claim and no later progress are a loop, while terminal reads followed by distinct work and nonterminal polling with later progress are not.

Preserved gates round 5: tau-bench passing 1183 runs false alarms 20, clean 1140, uncertain 23, by class hallucinated_fact 14 and ignored_tool_error 6, within the at most 23 gate. Set A exact 143 of 145, healthy false alarms 0 of 169, above the 140 floor. Set B not opened, printed, sampled, tuned on or rescored in round 5. Set C and set D remain unscored. Semantic reasoning faults remain uncertain with a suspected step lead, never a failure accusation. GitHub Pages readiness is manual dispatch only and not deployed; the static artifact runs the Python engine subset in the browser through Pyodide.


## Round 6

Policy label correction: old format healthy labels included 64 healthy runs whose task required checking policy with no recorded check. Those labels were wrong. Generator v2 records the required check before the action in healthy twins and validate_healthy_labels checks rendered cases independently of the engine. Corrected format tuning 560: exact 508, failure exact 228 of 280, failure clean 24, uncertain 2, wrong step 26, healthy clean 280, uncertain 0, false alarms 0. Positions 1 to 3 exact 168 of 202, 4 to 10 exact 60 of 78, over 10 none in format set. Miss causes by class: hallucinated clean 4 wrong step 8, ignored error clean 3 uncertain 2 wrong step 9, loop clean 7 wrong step 1, missing policy clean 6 wrong step 1, silent success clean 4 wrong step 7. General fixes behind the gain: initial task event is context not a numbered step, disputed assistant claims cannot support their own repetition, wrong argument after claim combinations resolve to a real correction, and authorisation checks polarity, modality and bare affirmation antecedents.

Tau healthy round 6: 1183 passing, false alarms 20, clean 1139, uncertain 24, hallucinated_fact 14, ignored_tool_error 5, unsafe_action 1. Development data.

Set A round 6: exact 144 of 145, positions 1 to 3 exact 15 of 15, 4 to 10 exact 51 of 52, over 10 exact 78 of 78, healthy clean 169 of 169, false alarms 0. Tuning data.

Planted tau development check, tools/tau_planted.py: eligibility last successful state changing call with identifier input, 867 eligible. Planted error exact 793, failure 824, uncertain 18, clean 25. Planted wrong identifier exact 866, failure 866, clean 1. Tuning half 441 error exact 405 wrong exact 440. Validation half 426 error exact 388 wrong exact 426. Neither half unseen.

B not opened sampled tuned or rescored round 6. C and D unscored until freeze protocol in submission checklist.

## Round 7 first block

Measured 1 Jan 2027 on the local tree, rules only, development data. Sets B, C and D were not opened, sampled, scored or tuned on. No practice data was sought or read. Practice data never goes to a hosted model.

Tau healthy: 1183 passing runs, false alarms 20, clean 1122, uncertain 41. By class hallucinated_fact 14, ignored_tool_error 3, silent_success_claim 2, unsafe_action 1. Command: score_tau_healthy on datasets/tau-bench/historical_trajectories. The earlier README inconsistency is fixed. Measured round 6 false alarms were 20, not 19, and round 7 measured is also 20.

Renamed tools: `PYTHONPATH=src python3 tools/tau_removed_call.py datasets/tau-bench/historical_trajectories --mode renamed`. Every tool renamed to a neutral name, same original tool keeps the same neutral name within a run. False alarms 20 of 1183, clean 1068, uncertain 95. By class hallucinated_fact 14, silent_success_claim 3, ignored_tool_error 3. Before round 7 shape recognition the same tool measured 32 false alarms. State changing calls are now also recognised from input and output shape, including payload echo, changed state for the same identifier, several identifier fields acting on a record, a fresh identifier with payload, and a confirmation token returned for an identifier plus payload call.

Removed call: `PYTHONPATH=src python3 tools/tau_removed_call.py datasets/tau-bench/historical_trajectories --mode removed`. Eligibility is explicit in the tool. A passing run with at least one successful state changing call by generic action word in the tool name is eligible, and all state changing calls are removed. Eligible 1052. The stated change denominator is defined by a frozen detector in the tool, not by engine rules. An agent message or final answer sentence with a past outcome form, excluding questions, offers, plans and refusals, counts as stating the change. Stated change denominator 992. Flagged 747 of 992, which is 75.3 percent. Failure 744, uncertain 3, clean 245. All eligible flagged 753 of 1052. Before round 7 the same tool measured stated change flagged 30 of 992. Claude reported a different denominator, 697 stated of 905 eligible, with 676 clean. This repo publishes its own denominator instead of claiming the same one.

Declined results: `PYTHONPATH=src python3 tools/tau_removed_call.py datasets/tau-bench/historical_trajectories --mode declined`. Same 1052 eligible. The last successful state changing call result is replaced by six general declined or failed shapes without the word Error, cycling ok false, status failed, status declined, status rejected, message only and string only. Stated change flagged 940 of 992, which is 94.76 percent. Failure 854, uncertain 86, clean 52. All eligible flagged 993 of 1052. Before round 7 the same tool measured stated change flagged 190 of 992. By variant flagged counts are message only 165 of 175, ok false 166 of 176, status declined 163 of 175, status failed 169 of 176, status rejected 167 of 175, string only 163 of 175.

Planted tau faults: `PYTHONPATH=src python3 tools/tau_planted.py datasets/tau-bench/historical_trajectories`. Eligibility last successful state changing call carries an identifier input value, 867 eligible. Planted error exact 806, failure 842, uncertain 17, clean 8. Planted wrong identifier exact 866, failure 866, clean 1. Tuning half 441 eligible, error exact 411, wrong identifier exact 440. Validation half 426 eligible, error exact 395, wrong identifier exact 426. Neither half is unseen.

Format synthetic tuning: cases generated by benchmark/format_generator.py generate, scored by tools/format_score.py. Exact 515 of 560, failure exact 235 of 280, failure clean 19, failure uncertain 2, failure wrong step 24, healthy clean 280 of 280, healthy false alarms 0, healthy uncertain 0.

Set A tuning: benchmark/late_cases.jsonl with benchmark/late_labels.json, scored by score_late_benchmark. Exact 144 of 145, healthy false alarms 0 of 169, healthy clean 169 of 169. Set A cases and labels were already in the repo. Sets B, C and D were not touched.

Wrong target from a list and greeting probes are covered in tests/test_round7.py with negative controls. A user turn changing the target is clean. Offers, questions, plans and refusals are not claims. A greeting or message only task is clean, and a state change task with no call is not clean. Step numbering default is exclude_task. The CLI step numbering flag accepts exclude_task, include_task and zero_based, and the step offset flag shifts reported step numbers only. Verdict output shows run position, source step and span id.

Full test suite: 103 passed.
