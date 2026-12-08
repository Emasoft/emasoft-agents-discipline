---
trdd-id: UZ4XE35Q
title: Windows test-port run-tests.mjs fails 18 of 19 rows because the gate-check root path is doubled on win32
column: backburner
status: tasked
created: 2026-12-08T23:34:58+0100
updated: 2026-12-08T23:34:58+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-08T23:34:58+0100
---

# Windows test-port run-tests.mjs fails 18 of 19 rows because the gate-check root path is doubled on win32

Found 2026-12-08 in CI run 48174772025 (7d889f6), job windows-latest / node 20 (log saved in reports_dev/win-ledger-rows/node20-48174772025.log; node 16 and node 24 also fail, node 22.14.0 is green). After the ledger-tests skip of TRDD-6XRW2V75 worked (all 11 skip lines printed, no ledger FAIL line), the job fails in the step npm run test:port (AD_RUNTIME=python), tests/run-tests.mjs: 1/19 passed. Each FAIL shows: gate-check: cannot inspect --root <tmp>/agents-discipline-test-X/<tmp>/agents-discipline-test-X: EINVAL (the absolute temp root is appended to itself with a forward slash). Cause not yet read in code: suspect the python oracle gate_check.py or run-tests.mjs joining an already absolute root onto the cwd on win32. Failing rows: args 2, scope 5, state 5, hierarchy 1, run 1, checks 1, leases 2, status log 1. Not yet checked: why node 22.14.0 is green (its job may not run test:port), and why macos node 16 and 20 show cancelled. Next: read the root handling in scripts/gate_check.py and tests/run-tests.mjs, write the narrowest fix, push to the winproof branch only.

## Approval log

- 2026-12-08T23:34:58+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
