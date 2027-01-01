# TraceProof Demo Script

Maximum 2 minutes, real screen recording, no slides as proof. Demo video link by Loom, YouTube, Vimeo or mp4.

1. Problem, one sentence: agents can sound successful while the recorded work failed, and judges need the earliest provable broken step with evidence.
2. Late failure: run a recorded example where the failure is after step 10, show first broken step, class, quoted evidence and timeline.
3. Healthy recovery: run a recovered error example, show clean verdict and recovered event, no false alarm.
4. Uncertain: run a semantic or missing evidence example, show uncertain, suspected lead only and missing evidence named.
5. TrajectDB: run `bash scripts/trajectdb_judge.sh examples traceproof_trajectdb_results.json`, show executed ATQL query, returned rows, timeline and diff for the failure.
6. Real data: Who&When exact 8 of 184 and validation 3 of 85 weakness, tau healthy false alarms 20 of 1183 development data, renamed tools false alarms 20 of 1183, removed call stated change flagged 747 of 992, planted tau error exact 806 of 867 and wrong identifier 866 of 867 with eligibility stated, format failure exact 235 of 280 healthy clean 280.
7. Disclosure: EvalForge existed before 15 Dec 2026 and informed evaluation approach, TraceProof code and checks are new, no practice answers hard coded, practice data never sent to hosted models.
