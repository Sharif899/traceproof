# TraceProof Submission Pack

Stage building, not submitted. Prepared 2 Jan 2027. Nothing in this pack has been sent to the organisers or entered in Spaces.

## Verified organiser rules, 2 Jan 2027

Source https://spaces.geekroom.co.in/hackathons/future-agi-hacks, crawled 2 Jan 2027.

1. Registrations and build phase run to 15 Jan 2027. Submission deadline is 15 Jan 2027, 23:59 IST, which is 19:29 WAT. Submit from the Spaces dashboard.
2. Round 1 mentoring and elimination 16 to 17 Jan 2027. Final round 23 Jan 2027.
3. Five tracks, USD 500 each, plus overall USD 1,500 and runner up USD 1,000. One project enters one track and can also win overall, but takes one prize.
4. Track 04 Best use of TrajectDB. Participants get recorded agent runs and the answers for the practice runs. Judges give new runs, know what broke, and the winner finds the most real failures with the fewest false alarms.
5. Pick one problem statement and one track when submitting. Any problem statement can go in any track.
6. Every submission must use Future AGI to evaluate, guard or observe its agent. Good use can earn up to 10 bonus points.
7. Judging out of 100 plus bonus. Real problem 25, works live 25, does not hallucinate 25, agent design 25.
8. Fair play. Project must run from its public repo. Judges try unseen things. Hard coded answers mean disqualification. Disclose what was built before 15 Dec 2026.
9. Nigeria payout was confirmed by Geek Room mail on 1 Jan 2027. Winners outside India can be paid by international remittance or USDC or USDT at winner verification.

## Track mapping, the one open blocker

Official page lists five tracks. The Spaces submission form checked read only on 1 Jan 2027 showed only four track options.

| Official track | Dashboard form option seen 1 Jan | Mapping |
|---|---|---|
| Track 01 Best agent for a real job | Best Agent for a Real Job | Exact |
| Track 02 Best agent that remembers | Best Agent That Remembers | Exact |
| Track 03 Beat our agent | Beat Our Agent | Exact |
| Track 04 Best use of TrajectDB | Not shown | Missing |
| Track 05 Best RL environment | Not shown | Missing |
| No official track with this name | Best Use of Future AGI | Unexplained |

Dashboard also showed team EvalForge solo, track not decided yet, no problem statement selected, 0 of 1 submitted. Do not assert Track 04 is selected.

Decision rule, fixed now. Ask the organisers the question below before submitting. If they answer, follow the answer exactly. If no answer by the 9 Jan submission, select Best Use of Future AGI only if the form still has no TrajectDB option, and write in the description first line that TraceProof is built for Track 04 Best use of TrajectDB and the form showed no TrajectDB option on the submission date. Screenshot the option list before selecting. Never select Beat Our Agent, Real Job or Remembers, because each has its own test that TraceProof is not built for.

Problem statement default is Engineering at enterprise scale, per Claude plan. TraceProof judges recorded coding and enterprise agent runs, so the fit is honest. Any problem can go in any track.

## Organiser question, ready to send, not sent

To team@geekroom.co.in. Subject Future AGI Hacks Track 04 form option and practice runs.

Hello Geek Room team,

I am registered solo as team EvalForge for Future AGI Hacks. My project TraceProof is built for Track 04, Best use of TrajectDB. It loads recorded agent runs, including TrajectDB spans, and returns the earliest provable failure step with quoted evidence, a clean verdict for healthy or recovered runs, and uncertain when evidence is missing.

Two questions before I submit.

1. In my Spaces submission form the track options are Best Agent for a Real Job, Best Agent That Remembers, Beat Our Agent and Best Use of Future AGI. There is no Best use of TrajectDB option. Which option should a Track 04 entry select so it is tested on the new recorded runs and competes for the TrajectDB prize?
2. The Track 04 page says participants get recorded agent runs and the answers for the practice runs. I could not find practice runs or practice data in my dashboard. Where are they, what format are the runs and answers in, and how is the first broken step numbered?

Thank you,
Sherif Olabode, team EvalForge

Sending this needs Sherif approval or the parent browser and mail route. It has not been sent by this prep.

## Practice runs

No practice runs were found in the dashboard sections checked on 1 Jan 2027, and none are in the repo. The official page promises recorded runs and practice answers for Track 04, so the organiser question above is the route.

If practice data arrives, it stays local. Download outside the repo. Never paste, upload or screenshot it into Claude, ChatGPT, Gemini, Groq, the live page or GitHub. Score counts only.

```bash
cd ~/workspace/traceproof
python3 tools/practice_score.py RUNS ANSWERS --split tuning --baselines
python3 tools/practice_score.py RUNS ANSWERS --split heldout --baselines
```

Share counts and generic error types only. Tuning split may guide general fixes. Heldout split is scored once at freeze. Confirm step numbering from the answers format before scoring. The scorer supports exclude_task, include_task and zero_based, plus step offsets.

Practice scorer smoke proof is already recorded on public examples, exact 3 of 3. No practice score is claimed.

## Form answers, ready to paste at submission

Project name TraceProof

Track Track 04 Best use of TrajectDB, subject to the mapping rule above.

Problem statement Engineering at enterprise scale.

One line summary TraceProof finds the earliest provable failure in a recorded agent run and cites the exact step evidence, or says clean or uncertain.

Description, 3 to 5 sentences. Agents can sound successful while the recorded work failed. TraceProof loads TrajectDB spans and common trace exports, normalises them into one chronological event model, and checks the trajectory with deterministic evidence rules. It returns the first broken step, failure class, quoted evidence, confidence and a Future AGI evaluation payload, and it returns clean for healthy or recovered runs and uncertain when evidence is missing. Judges can run it from the public repo or the live page on unseen recorded runs. No practice answers are hard coded.

How Future AGI was used. TraceProof ingests runs into local TrajectDB v1.14.2, reads spans back, judges from the read back spans, queries with ATQL TRAJECTORY and compares with DIFF TRAJECTORIES. File mode and TrajectDB mode verdicts matched 184 of 184 on Who&When and 3 of 3 on examples. The local Future AGI Agent Learning Kit 0.3.8 evaluation path is proved. Hosted Future AGI scoring is not proved and is not claimed. Every verdict includes a Future AGI evaluation payload.

Three features. Earliest provable failure step with quoted evidence and event references. Clean and uncertain verdicts that refuse to invent failures or flag recovered errors. TrajectDB ingest, readback, ATQL query rows, timeline and diff in one judge command.

Tech stack Python, deterministic evidence rules, TrajectDB, Future AGI Agent Learning Kit, GitHub Pages, Pyodide.

Public repo https://github.com/Sharif899/traceproof

Live demo https://sharif899.github.io/traceproof/

Disclosure EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark and failure checks are new work built for this hackathon. No practice answers are hard coded. Benchmark labels received no fluent human validation claim. Set C is publicly available in git history, not sealed, and is scored once at freeze with the result published whatever it gives.

## Freeze readiness

Local head checked 2 Jan 2027 is baf0f7b. Public head last verified is bbf8901. Parent must confirm which commit is public before tagging, because local and public heads differ in the records.

Tests rerun 2 Jan 2027 in the local venv, 103 passed. Example CLI runs for clean_booking, ignored_error and trajectdb_spans all returned verdicts.

Freeze v1 on Wed 6 Jan 2027 after gates H1 to H10 in the Claude submission plan. Tag v1, deploy Pages from the tag, verify the live page matches the tag, then score C and record the demo from the same tag on Thu 7 Jan. Submit v1 on Sat 9 Jan and save the receipt. Editing after submission is allowed, so v2 may replace v1 only under the rule fixed in the Claude plan, decided by Tue 12 Jan before set D is scored on Wed 13 Jan.

## Set C scoring plan

Set C is 390 cases, 150 failure and 240 clean, unscored, publicly available in git history, not sealed. It was removed from the working tree and preserved outside the repo. Hashes verified 2 Jan 2027 without reading case text. Cases sha256 09da7b26755283b5920b138e4230990f133a89761c7481cee9b5656eb8179852 and labels sha256 6f5f054efb633cafaa88b039d9d63c08c6f9079dd904fb33ad38bf5259c1fca5 match benchmark/sealed_manifest.json. Generator hash also matches.

Do not restore C into the public repo. Score it once on the frozen v1 tag from the private copy, counts only.

```bash
cd ~/workspace/traceproof
git checkout v1
PYTHONPATH=src .venv/bin/python -c "import json; from traceproof.late_benchmark import score_late_benchmark; print(json.dumps(score_late_benchmark('/home/hatch/workspace/traceproof_private_docs/sealed_c_removed/sealed_c_cases.jsonl','/home/hatch/workspace/traceproof_private_docs/sealed_c_removed/sealed_c_labels.json'), indent=2))"
```

Publish exact step total and by position group, baselines, healthy false alarms, clean and uncertain counts, and failure class table, whatever the result. No engine change because of C. Docs only commit after scoring, with the scored commit named. Set B stays untouched. Set D stays unscored until 13 Jan.

## Demo recording readiness

Script with timings is in docs/demo_script.md. Maximum 2 minutes. Record from the frozen v1 tag on 7 Jan, real screen, captions if narration is unavailable, no cuts inside a run. Publish the video, check it opens signed out, and put the link in the form. If the live page does not match the tag, record the local judge command and repo route instead and leave the live link out of the form.

Recording checklist. Fresh clone of v1, tests pass, examples folder ready, TrajectDB judge command rehearsed, browser signed out page check, captions written from the script, export file checked for sound and readable text, duration at or under 2 minutes.

## Remaining blockers for parent

1. Signed in Spaces check for current track options, problem statement list and practice runs. Generic subagent cannot operate the live browser.
2. Send organiser question after Sherif approval, or confirm the answer already arrived by mail.
3. Confirm public head against local baf0f7b before freeze tagging.
4. Record and upload demo video on 7 Jan from v1.
5. Submit v1 on 9 Jan only through the authorised signed in session and save the receipt. Not submitted in this prep.
