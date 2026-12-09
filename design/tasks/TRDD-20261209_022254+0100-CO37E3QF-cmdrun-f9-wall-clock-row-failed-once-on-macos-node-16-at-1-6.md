---
trdd-id: CO37E3QF
title: cmdrun F9 wall-clock row failed once on macOS node 16 at 1.69s against a 1.5s limit
column: backburner
status: tasked
created: 2026-12-09T02:22:54+0100
updated: 2026-12-09T02:42:10+0100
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
