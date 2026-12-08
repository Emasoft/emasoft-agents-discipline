---
trdd-id: 6XRW2V75
title: Windows ledger-tests suite fails 20 rows on node 16 20 22 24
column: backburner
status: tasked
created: 2026-12-08T14:24:57+0100
updated: 2026-12-08T14:26:53+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-08T14:24:57+0100
parent-trdd: 2U56GG7S
---

# Windows ledger-tests suite fails 20 rows on node 16 20 22 24

Derived from TRDD-2U56GG7S. Run 48067484643 (head aa3e9bd), jobs windows-latest node 16/20/22/24: 20 FAIL lines each, and the four extracted FAIL lists are identical (diff -q between node 16 and node 20 printed nothing; 16=24 and 20=22 diffs also matched). Failing row groups (read from the node 16 list): U+001C acceptance rows exit 127; weak-but-real and echo-chained checks exit 1 want 0 while the re-run said all passed; sleep past small re-run budget; hex and octal budget rows say budget exhausted; kill -9 $$ renders exit 1; ledger changing or disappearing mid-run gives verdict VOID; allowed & forms; read-only 0444 ledger. Hypothesis NOT yet verified: stable-read VOID false positive from win32 stat or ino values. Logs: refetch with gh run view 48067484643 --log (scratch copies in /tmp). Next: read one failing row end to end in the suite source and the checker's stable-read code.

## Approval log

- 2026-12-08T14:24:57+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Findings 2026-12-08

Read: ledger-check.mjs:941-948 turns ANY throw from readStableRegularFile (lib/gates.mjs:122) into ledgerChanged=true, i.e. verdict VOID; so the VOID rows only say 'it threw', not why. The throw sources on win32 are the sameSnapshot/sameFileIdentity/ino comparisons and assertRegularSingleLink (single-link check). Cause NOT yet observed: next step is a probe that prints the caught error message on windows-latest. The other row groups (U+001C exit 127, kill -9 exit 1, budget rows, 0444) are separate symptoms; do not assume one cause.
