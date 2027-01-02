# TraceProof Submission Checklist

Stage building, not submitted. Organiser mail on 1 Jan 2027 extended submission to Fri 15 Jan 2027, replacing Thu 7 Jan 2027 19:29 WAT. The Spaces dashboard announcement on 1 Jan 2027 at 16:35 WAT says the deadline is extended, registrations and the build phase are open until 15 January, registrations close 23:59 IST, and the project submission deadline is 15 January. The dashboard timeline shows the build phase submission window ending 15 Jan 2027 19:29 WAT, which is 23:59 IST. The announcement gives the project deadline as 15 January without separately repeating a time, so 19:29 WAT is the working cutoff from the dashboard timeline, not a separately stated project cutoff time. Editing after submission is explicitly allowed. Keep improving until the deadline and edit the submission from the dashboard. Aim to submit a solid version well before 15 Jan.

Dashboard state checked read only on 1 Jan 2027: team EvalForge solo confirmed, track shows not decided yet, no problem statement selected, 0 of 1 required form submitted, draft in progress last updated 30 Dec, nothing submitted. No practice runs or practice data were found in the dashboard sections checked. Do not claim practice data is waiting in Spaces.

## Plan to 15 Jan

1. Sat 2 Jan: Sherif checks Spaces for cutoff time, registration, whether entries can be edited, and practice runs. Editing is already confirmed allowed. Practice runs were not found on 1 Jan, so ask organisers where practice runs are if Track 04 practice was promised.
2. Sun 3 to Tue 5 Jan: practice tuning counts only if practice data arrives, scored locally by Sherif. Counts and generic error types only are shared. Practice data never goes to a hosted model, Claude, a coding agent, the live page or GitHub.
3. Mon 4 Jan: decision point. If 15 Jan is not confirmed, freeze Tue 5 Jan and submit Wed 6 Jan.
4. Wed 6 Jan: freeze and tag v1 after gates H1 to H10, deploy Pages from the tag, verify live match.
5. Thu 7 Jan: score set C once on v1, record demo from v1, then the practice heldout split once if practice data exists.
6. Fri 8 Jan: docs only C results and final link checks. Sat 9 Jan: submit v1, save the receipt.
7. Sat 9 to Tue 12 Jan: v2 work on a branch, main and live page unchanged unless every gate passes.
8. Tue 12 Jan: freeze v2 and decide whether it replaces v1, before scoring set D.
9. Wed 13 Jan: score set D once, then update the entry if v2 was chosen.
10. Thu 14 to Fri 15 Jan: buffer only, working cutoff Fri 15 Jan 19:29 WAT.

## Track and form

1. Submission form track options shown in the dashboard: Best Agent for a Real Job, Best Agent That Remembers, Beat Our Agent, Best Use of Future AGI.
2. No Track 04 TrajectDB selection is shown in the dashboard. Track selection mapping needs Sherif or organiser confirmation before submission. Do not assert Track 04 is selected.
3. Every project must use Future AGI to evaluate, guard or observe its agent. The form asks how Future AGI was used.
4. Form requires project name, track, one line summary, 3 to 5 sentence description, demo video, public GitHub repo, live deployment URL, how Future AGI was used, three feature bullets, and tech stack.
5. Demo video maximum 2 minutes, link by Loom, YouTube, Vimeo or mp4.
6. Optional pitch deck maximum 10 slides, social post, and up to 5 screenshots.

## Done

1. Registration confirmed solo, team EvalForge.
2. Public repository and GitHub Pages live page https://sharif899.github.io/traceproof/
3. Deterministic engine, TrajectDB loader and judge command, Future AGI local evaluation.
4. Practice scorer counts only, local route, with explicit step numbering option.
5. Round 7 first block engine work, measured in docs/dataset_results.md.

## Sherif only

1. Sign in to Spaces and confirm track selection mapping and problem statement.
2. Ask organisers where practice runs are if Track 04 practice was promised, since none were found on 1 Jan.
3. If practice data arrives, download it outside the repo on his own computer. Do not paste, upload or screenshot it into Claude, a coding agent, Gemini, Groq, the live page or GitHub. Practice data never goes to a hosted model.
4. Note format, step numbering and uncertain scoring. Ask organisers if unclear.
5. Run `python3 tools/practice_score.py RUNS ANSWERS --split tuning --baselines`. Share counts and generic error types only. Heldout split once at freeze.
6. Approve final submission wording, demo video and disclosure. Submit and save received proof.

## Deployment checks after final commit

1. Run Pages workflow again after final push. Page needs jsDelivr CDN for Pyodide, stated in README.
2. Signed out phone and computer: examples, one JSON upload, folder choice, report export. Record expected and actual verdicts.
3. Browser developer tools: confirm static upload sends no request carrying the run.
4. Fresh clone, tests, README commands, CI green on final commit.

## Demo maximum 2 minutes

Use docs/demo_script.md and docs/submission_pack.md. Real recording: problem, late failure with quoted evidence, healthy recovery clean, uncertain missing evidence, TrajectDB query rows, real data results with one weakness, disclosure.

## Freeze scoring C and D

1. Before scoring write final commit, metrics, and that no engine change follows.
2. Confirm D recorded hash and writer. Restore C outside repo from public history and check hashes against benchmark/sealed_manifest.json. C is publicly available, not sealed.
3. Score C once on Fri 8 Jan on v1. Score D once on Wed 13 Jan after the v2 decision.
4. Publish exact step by position, false alarms, clean, uncertain, baselines. Publish bad results too.
5. Only crash fixes afterwards, and say scores belong to the earlier commit if one is made.

## Disclosure

EvalForge existed before 15 Dec 2026 and informed the evaluation approach. TraceProof code, TrajectDB integration, interface, benchmark and failure checks are new work built for this hackathon. No practice answers are hard coded. Nigeria payout confirmed by Geek Room mail 1 Jan 2027, international remittance or USDC or USDT at winner verification.
