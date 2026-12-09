---
trdd-id: PDUI27RL
title: hardening regex worker-startup budget row failed once on macOS node 20
column: backburner
status: tasked
created: 2026-12-09T03:10:14+0100
updated: 2026-12-09T03:21:37+0100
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
