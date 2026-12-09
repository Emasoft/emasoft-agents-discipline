---
trdd-id: PDUI27RL
title: hardening regex worker-startup budget row failed once on macOS node 20
column: backburner
status: tasked
created: 2026-12-09T03:10:14+0100
updated: 2026-12-09T03:43:22+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-09T03:10:14+0100
---

# hardening regex worker-startup budget row failed once on macOS node 20

## Approval log

- 2026-12-09T03:10:14+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Findings 2026-12-09

Seen once: CI run 48210033890 (sha f9f5dac), macos-latest node 20 (job 147983601490, log reports_dev/win-ledger-rows/48210033890-147983601490.log line 260): FAIL 'regex: worker startup is outside the match budget and concurrency is capped'. The log shows the row's own printed gate report (APPROVAL REQUIRED GATES:G1 ... CHECK: node simple.mjs, EXPECT: /total: \d+ items/, a temp dir named agents-discipline-hardening-*); the assertion text that failed was not read, and the test source was not read. The row is a timing-budget test (its name says match budget and concurrency cap) and the run was on a shared macOS runner; the same row passed in the other macOS and ubuntu jobs of the same run by job conclusion only. NOT shown: a cause, whether it is load, and whether it ever failed before (earlier runs were not searched for it). The change under test (TRDD-2U56GG7S step 3, ledger checkers and ledger tests) does not touch the gate-check regex path as far as the diff shows; that is not a proof. SAMPLE: 1 observed failure. TRIGGER to leave backburner: a second red cell naming this row; then read the test source and the assertion text first.

## SAMPLE UPDATE 1 (2026-12-09)

Final job list of run 48210033890 read with gh: the regex row failed in the macOS node 20 job; the other 7 jobs were green by job conclusion (the regex row's own lines were not read in those jobs). Still sample 1; cause not shown.

## SAMPLE UPDATE 2 (2026-12-09)

SECOND FAILURE, same job: run 48212607608 (sha 2e2822e, attempt 1) macOS node 20, the row 'regex: worker startup is outside the match budget and concurrency is capped' failed again (log reports_dev/win-ledger-rows/48212607608-147992345296.log lines 260 and 517). The failing gate differs: G1 now ('EXPECT regex exceeded 250ms; exit=0; EXPECT=not matched; output=total: 42 items'), G2 in run 48210033890 (same message); the other gates PASS. The macOS node 20 job was green in run 48208841727 (sha 1d31612, by job conclusion). Neither of the two failing runs changed gate-check.mjs, its Python twin or the hardening test; the commits between 1d31612 and 2e2822e touch only tests/ledger-tests.mjs, tests/cmdrun_tests.py, one fixture and cards. READ IN THE CODE (gate-check.mjs lines 524-585, lib/regex-worker.mjs, constants REGEX_TIMEOUT_MS=250, REGEX_STARTUP_TIMEOUT_MS=5000, MAX_REGEX_WORKERS=4): the 250 ms match timer starts on the worker 'online' event, and the worker module only registers its message listener after its ESM import of node:worker_threads has run, so worker module load time sits INSIDE the 250 ms budget; the comment in the code says 'process startup ... not regex time'. HYPOTHESIS, NOT SHOWN (no run, no timing of the gap between 'online' and the first result): on a slow or busy macOS runner that gap can exceed 250 ms, so a simple regex is reported as exceeding the budget; a fix would start the match timer on a 'ready' message posted by the worker after it registers its listener (and the same in the Python twin, if it has the same shape). NOT done: no code change, because it touches a security timing mechanism outside the scope of TRDD-2U56GG7S and needs its own decision. A rerun of the failed job was started (attempt 2 of run 48212607608); its result goes on this card.

## SAMPLE UPDATE 3 (2026-12-09)

RERUN PASSED: attempt 2 of run 48212607608 re-ran only macOS node 20 (started 2026-12-09T02:35:42Z, completed 02:41:28Z, success; the other 12 jobs carry attempt-1 timestamps 02:22:56Z-02:28:23Z, all 13 read with gh). So the row is INTERMITTENT on this job: failed in runs 48210033890 and 48212607608 attempt 1, passed in 48208841727 and in the 48212607608 rerun. PROBE (reports_dev/step3o-online-timing.mjs, scratch, local only, Node v26.13.1 not 20, idle laptop, 8 sequential workers on the real lib/regex-worker.mjs): online fires at 11.5-26.3 ms after new Worker, the first reply follows 0.9-2.5 ms later. So the worker module load that sits inside the 250 ms match budget costs about 1-2 ms locally, which makes the module-load hypothesis in SAMPLE UPDATE 2 WEAK there; the sentence in SAMPLE UPDATE 2 'so worker module load time sits INSIDE the 250 ms budget' is a statement of code order that the probe confirms for Node 26 only; it is not shown on Node 20 or on a CI runner. OTHER CANDIDATES, from reasoning only, NOT tested: (1) the match timer is a setTimeout on the main thread; if the main event loop is blocked for more than 250 ms (several gates run in the same process under --jobs), Node runs the expired timer before it delivers the worker reply, which yields 'regex exceeded 250ms' with a correct result (the failing lines show exit=0 and the right output); (2) runner CPU contention with four workers. Cause not shown; no code change proposed yet.
