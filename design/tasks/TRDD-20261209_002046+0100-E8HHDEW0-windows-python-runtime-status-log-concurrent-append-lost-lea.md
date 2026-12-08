---
trdd-id: E8HHDEW0
title: Windows python runtime status log concurrent append lost leaf-3 started once in run-tests
column: backburner
status: tasked
created: 2026-12-09T00:20:46+0100
updated: 2026-12-09T00:20:46+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-09T00:20:46+0100
---

# Windows python runtime status log concurrent append lost leaf-3 started once in run-tests

Seen once: run 48184455690 (ad4f0d0), windows-latest node 20, test:port step, tests/run-tests.mjs under AD_RUNTIME=python: FAIL 'status log: appends, and appends survive concurrency', status log missing 'leaf-3 started' (18/19 passed). The same row passed 19/19 in the earlier Windows run 48183004401 on the same code path, so it is either a flake or a lost-write race in the python status-log append on Windows. Not read yet: the python append code, and whether other Windows jobs in this run saw it (node 16 and 24 did not fail on it). Log: reports_dev/win-ledger-rows/n20-48184455690.log line near 23:17:11. Parent context: TRDD-6XRW2V75 and TRDD-2U56GG7S.

## Approval log

- 2026-12-09T00:20:46+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
