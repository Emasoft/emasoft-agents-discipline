---
trdd-id: 6XRW2V75
title: Windows ledger-tests suite fails 20 rows on node 16 20 22 24
column: backburner
status: tasked
created: 2026-12-08T14:24:57+0100
updated: 2026-12-08T16:47:56+0100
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
Probe round (6e67320, run 48071226905, windows jobs red as before): zero 'ledger-check debug:' lines in the full run log. Not conclusive either way: ledger-tests.mjs spawns the checker with execFileSync (lines 1419, 1461); on a zero exit stderr is dropped, on a non-zero exit it is appended to the row output (1423, 1465) but rows print only selected lines. So either the catch is not reached (VOID came from a content mismatch, readStableRegularFile(...) !== text) or the stderr is not surfaced. The earlier wording 'VOID only says it threw' was too strong: VOID also fires on a content mismatch. Next probe must print which branch fired to stdout, and cover the non-VOID groups (U+001C exit 127, kill -9, budgets, 0444, weak-but-real and echo-chained exit 1 with all passed). The 6e67320 probe line is temporary: remove it when the cause is known.
Probe round 2 (run 48078303097, 1628918; log read from the windows node 20 job log, run-level log held no windows lines): tests/win-stable-read-probe.mjs printed 'pass 1: read ok, same-as-written=true', 'pass 2: read ok, same-as-written=true', 'PROBE OK'. Decision rule set before reading: PROBE OK means readStableRegularFile accepts a plain untouched file on windows, so the stat/ino/single-link hypothesis for the plain read is NOT supported; the VOID and exit-1 rows must come from something else (a content mismatch between the START text and the re-read, the receipt write path, or the mid-run mutation itself). The node 20 FAIL list is the same 20 rows as run 48067484643 (only the U+001C rows differ, by log rendering of the control character). Zero 'ledger-check debug:' lines in that job log, same caveat as before (stderr only surfaces on non-zero exits and only selected lines are printed). Rows 'weak-but-real' and 'echo chained' exit 1 although 'all passed' was printed: the failure is after the re-run, so the next probe belongs in the receipt-write and final-verdict path, not in the read. The probe step and tests/win-stable-read-probe.mjs are temporary.
Round 3 (run 48087219099, 8e8f3a2, file-based debug line, read from the node 16/20/24 job logs; node 22.14.0 is a separate job definition with no probe, uncovered): each job wrote 19 lines: 16 'reread=same complete=false' and 3 'reread=same complete=true', no mismatch and no throw line. Local macOS run of the same suite writes 20 lines: 10 false, 8 true, 1 mismatch, 1 throw. So on windows (a) 6 more rows end with complete=false, which gives exit 1 although 're-ran: all passed' was printed, and (b) the two mid-run rows (mismatch, throw) wrote no line: not explained yet (the row may spawn the checker with its own env, or the append failed inside the swallowed catch). 'complete' = rows verified && evidenceOk && artifactsOk && reproFailed==0 && unbacked==0 && malformed==0 (ledger-check.mjs ~889); the stable-read hypothesis is out for these rows. Next (83eecc8): the debug line carries each of the six inputs. TEMPORARY CODE TO REMOVE once the cause is fixed: LEDGER_CHECK_DEBUG_FILE block in scripts/ledger-check.mjs (appendFileSync, debugWhy), the workflow env LEDGER_CHECK_DEBUG_FILE and the 'Print the ledger checker debug file' step, the 'Probe readStableRegularFile' step and tests/win-stable-read-probe.mjs. Stop rule: remove all of it after the round that names the cause.
CAUSE FOUND (run 48094619729, dfd0253, reproDetail lines from the windows node 16/20/24 job logs; node 20 read in full): the failing rows fail because the checker re-runs every acceptance through execFileSync('/bin/bash', ['-o','pipefail','-c', cmd]) (ledger-check.mjs ~776) and on windows-latest that path does not exist: reproDetail reads 'cannot run /bin/bash — the ledger re-run requires it (see SECURITY.md)' for echo, node -e, kill -9, tee, test -f, ls, the U+001C rows and others. Rows that then follow are consequences: 're-run budget exhausted' (budget rows), mid-run edit/delete rows never mutate the ledger because their acceptance never runs (so no mismatch or throw line), reproFailed counts rise, complete=false, exit 1. The stat/ino and stable-read hypotheses are WRONG; PROBE OK stands. This is the not-yet-ported shell dependency that TRDD-2U56GG7S exists to remove (ledger-check adopting cmdrun, steps 3 to 8 not started). Decision needed from the owner: (a) skip these rows on win32 when /bin/bash is absent, with the reason printed, as an interim, or (b) wait for the cmdrun adoption. Cleanup done per the stop rule: all temporary debug code removed in the commit that follows this entry.
