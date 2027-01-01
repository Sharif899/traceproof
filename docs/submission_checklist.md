# TraceProof Submission Checklist

Stage building, not submitted. Freeze Tue 5 Jan 2027 23:59 WAT. Submission closes Thu 7 Jan 2027 19:29 WAT. Target submit Wed 6 Jan, Thursday buffer only.

## Done

1. Registration confirmed solo, team EvalForge, Track 04 TrajectDB target.
2. Public repository and GitHub Pages live page https://sharif899.github.io/traceproof/
3. Deterministic engine, TrajectDB loader and judge command, Future AGI local evaluation.
4. Round 6 policy label fix, later agent claim ignored error recall, shared short identifiers.
5. Practice scorer counts only, local route.

## Sherif only

1. Sign in to Spaces, download practice runs, answers and terms outside repo on own computer. Do not paste, upload or screenshot them into Claude, coding agent, Gemini, Groq, live page or GitHub.
2. Note format, step numbering and uncertain scoring. Ask organisers if unclear.
3. Run `python3 tools/practice_score.py RUNS ANSWERS --split tuning --baselines`. Share counts and generic error types only. Held out split once at freeze.
4. Choose problem statement and confirm Track 04 in form.
5. Approve final submission wording, video and disclosure. Submit and save received proof.

## Deployment checks after final commit

1. Run Pages workflow again after final push. Page needs jsDelivr CDN for Pyodide, stated in README.
2. Signed out phone and computer: four examples, one JSON upload, folder choice, report export. Record expected and actual verdicts.
3. Browser developer tools: confirm static upload sends no request carrying the run.
4. Fresh clone, tests, README commands, CI green on final commit.

## Demo 2 to 3 minutes

Use docs/demo_script.md. Real recording: problem, late failure with quoted evidence, healthy recovery clean, uncertain missing evidence, TrajectDB query rows, real data results with one weakness, disclosure.

## Freeze scoring C and D

1. Before scoring write final commit, metrics, and that no engine change follows.
2. Confirm D recorded hash and writer. Restore C outside repo from public history and check hashes against benchmark/sealed_manifest.json. C is publicly available, not sealed.
3. Tue night score final commit once on C and D. Score 43ee412 in same session as stated comparison.
4. Publish exact step by position, false alarms, clean, uncertain, baselines. Publish bad results too.
5. Only crash fixes afterwards, and say scores belong to earlier commit if one is made.

## Disclosure

EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark and failure checks are new work built for this hackathon. No practice answers are hard coded. Nigeria payout route still needs organiser confirmation in writing.
