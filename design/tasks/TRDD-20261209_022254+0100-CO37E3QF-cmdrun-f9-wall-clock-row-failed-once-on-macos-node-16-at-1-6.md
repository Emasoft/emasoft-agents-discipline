---
trdd-id: CO37E3QF
title: cmdrun F9 wall-clock row failed once on macOS node 16 at 1.69s against a 1.5s limit
column: backburner
status: tasked
created: 2026-12-09T02:22:54+0100
updated: 2026-12-09T04:52:48+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-09T02:22:54+0100
---

# cmdrun F9 wall-clock row failed once on macOS node 16 at 1.69s against a 1.5s limit

## Approval log

- 2026-12-09T02:22:54+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Findings 2026-12-09

Seen once: CI run 48203212720 (sha 18710fb), macos-latest node 16 (job 147960516754, log reports_dev/win-ledger-rows/48203212720-mac16-147960516754.log line 969): FAIL 'F9: a fast command filling the 4 MiB cap on both stdout and stderr still answers promptly under a 1500ms timeout, not a false 124 (1.69s)', with status 0 and timed_out false, so the command finished correctly. The row is in skills/agents-discipline/tests/cmdrun_tests.py near line 1218 and asserts _f9_elapsed < 1.5 on wall-clock time, measured around a python child that writes 8 MiB, plus python start-up, on a shared runner. READ: the elapsed-time part of the assertion duplicates the supervisor timeout and measures runner load; the status and timed_out parts are the real check. NOT measured: whether other macOS or ubuntu cells ran this row under 1.5 s with margin (this run's other 3 macOS and 3 ubuntu jobs passed it), and cmdrun was not changed by TRDD-2U56GG7S step 3. SAMPLE: failed in 1 observed run. TRIGGER to leave backburner: a second red cell naming this row; then decide between dropping the elapsed clause or giving it a wider limit (e.g. 5 s, still far below the 64 MiB-era 124 behaviour it guards against). Parent context: TRDD-2U56GG7S.
CORRECTION (2026-12-09): the sentence above that says the other 3 macOS and 3 ubuntu jobs passed this row is wrong: run 48203212720 had 2 other macOS jobs (node 20 and 24) and 3 ubuntu jobs, and they passed by job conclusion only; the F9 line itself was not read in any of them. SAMPLE UPDATE: run 48206089850 (sha dd9a2c8) macOS node 16 passed by job conclusion (F9 line not read). So macOS node 16 failed this row in 1 of 2 observed runs, no cause shown, one observation, not shown to be runner load. Card stays backburner.
SAMPLE UPDATE 2 and DECISION (2026-12-09): the row failed a SECOND time: CI run 48210033890 (sha f9f5dac), job 'cmdrun unit suite / macos-latest' (147983601414, log reports_dev/win-ledger-rows/48210033890-147983601414.log line 364): F9 ... (1.53s), status 0, timed_out false. Both observed failures are on macOS runners and show a correct answer that took slightly over the 1.5 s clock. TRIGGER met (second red cell). DECISION by the main agent, applied in tests/cmdrun_tests.py: the elapsed clause is widened from < 1.5 to < 5.0 with a why-comment; the status 0 and timed_out not True checks stay unchanged, and they are what detects a false 124. This is the agent's own decision (no user input); revert it if a later failure shows the row should have kept the tight clock. Not verified: a CI run with the widened bound.

## SAMPLE UPDATE 3 (2026-12-09)

WITHDRAWN: the 'far below the 64 MiB-era 124 behaviour' claim in the first paragraph was never verified; ignore it. The title says 'failed once' but the row failed twice (1.69 s, 1.53 s, both macOS, status 0, timed_out false). Cause still NOT shown; runner load is only the suspect. The only passing reading seen: 2.94 s in a local full-suite run (npm-test-prepush6.log line 779), already above the old 1.5 s bound, so the old bound was fragile locally too. The code comment in cmdrun_tests.py now says the same (cause not shown, 5.0 s is a guess, revert if a run fails above 5.0 s).

## SAMPLE UPDATE 4 (2026-12-09)

Passing F9 readings now on record, same row, run 48212607608 (sha 2e2822e, 5.0 s bound): macOS cmdrun unit suite 0.67 s (reports_dev/win-ledger-rows/48212607608-a2-147998196308.log line 363, 100 PASS / 0 FAIL; the log is stamped in the attempt-1 window, the job was carried into attempt 2), Windows node 20 0.59 s, local macOS full-suite run 2.94 s. Failing readings on macOS: 1.69 s and 1.53 s. So passing readings on one macOS CI runner type span at least 0.67 s to the 1.5-1.7 s failures, and the local run sat at 2.94 s; the spread is wide and its cause is still not shown.

## DECISION STATUS (2026-12-09)

Raising the F9 time bound in tests/cmdrun_tests.py from 1.5 s to 5.0 s was MY OWN decision, not ratified by the user. Readings behind it: 0.59 s Windows CI, 0.67 s macOS CI, 0.78 s ubuntu CI, 2.94 s on the laptop; failures at 1.53 s and 1.69 s on macOS CI. The value 5.0 is a guess, the cause of the slow runs was not shown. It stays in force until the user answers; revert it if a run fails above 5.0 s or the user says so.
