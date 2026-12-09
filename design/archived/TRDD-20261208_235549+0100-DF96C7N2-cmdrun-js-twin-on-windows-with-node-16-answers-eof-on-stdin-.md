---
trdd-id: DF96C7N2
title: cmdrun JS twin on Windows with node 16 answers EOF on stdin in all 92 parity rows
column: complete
status: archived
created: 2026-12-08T23:55:49+0100
updated: 2026-12-09T01:13:30+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-08T23:55:49+0100
---

# cmdrun JS twin on Windows with node 16 answers EOF on stdin in all 92 parity rows

Found 2026-12-08 in CI run 48179978530 (b98e744), job windows-latest / node 16 (log in reports_dev/win-ledger-rows/node16-48179978530.log): the cmdrun parity suite in npm test prints 0 PASS / 92 FAIL / 1 SKIP. Each row shows the py oracle answering correctly while the JS twin answers bad_request with reason 'invalid request: EOF: end of file, read', tree_kill taskkill: the JS supervisor or worker fails to read its request from stdin on node 16 on win32. The same suite is 92 PASS on windows node 20 and 24 (and cmdrun unit suite windows is green on node 20), so this is node 16 specific. It was hidden before because the ledger-tests rows failed earlier in the npm test chain. Not read yet: the stdin read in cmdrun.mjs main/worker (readSync on fd 0 raising EOF on a Windows pipe in node 16 is the suspect). Next: read the stdin read code and make it tolerate the EOF error, or decide whether node 16 on Windows is in scope.

## Approval log

- 2026-12-08T23:55:49+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-09T00:46:19+0100 — column → dev. fix being applied by a worker after the node 16 Windows failure reproduced on rerun
- 2026-12-09T01:13:30+0100 — COMPLETE by main-agent@agents-discipline. CI run 48192647820 (sha 0bcd301) completed success on every cell; 6XRW2V75 closes with the /bin/bash skips still in place until step 3 of TRDD-2U56GG7S.

## Findings 2026-12-09

Code reading (nothing run): the JS answer on node 16 Windows is 'invalid request: EOF: end of file, read', which is libuv's UV_EOF text from a read call. scripts/lib/cmdrun.mjs has two synchronous stdin loops, readAllStdin (lines 2707-2747) and readlineSyncOneLine (lines 2266-2304). Each calls fs.readSync(0, ...) and handles only EAGAIN/EWOULDBLOCK in the catch, then rethrows; end of input is recognised only as n === 0. HYPOTHESIS, not measured: on this Node version and platform readSync on a pipe throws an error with code 'EOF' at end of input instead of returning 0, so every request fails after its data was read. Node 20 and 24 on Windows pass the same rows, consistent with a version difference. Candidate fix, not applied: in both catch blocks treat exc.code === 'EOF' as n = 0 (break). The one node 16 row that does not carry the EOF text ('timeout: short deadline kills the sleep', py timed_out true, js false) is not shown to share this cause.
SOURCE for the hypothesis: nodejs/node issue 35997 reports that fs.readSync on fd 0 throws 'EOF: end of file, read' on Windows when stdin is a pipe, on Node 14.15; the fix version was not found. The parity driver (tests/cmdrun_parity.mjs, function ask) feeds the request with spawnSync input, i.e. a pipe, so the JS twin does get data and then reaches end of input. Attempt 2 of run 48184455690 failed windows-latest node 16 again, so this one reproduces. A worker is applying the candidate fix (treat code EOF as end of input in both loops); the result is judged by the next Windows node 16 run, not by this note.
READ (attempt 2 of run 48184455690, saved log reports_dev/win-ledger-rows/a2-n16.log): windows-latest node 16 has 92 FAIL lines again, 91 with the text 'EOF: end of file, read' and one without. UNEXPLAINED, listed separately: 'timeout: short deadline kills the sleep' (py timed_out true, js false); the EOF fix may leave it red. WRITE SIDE: writeFully (cmdrun.mjs lines 2039-2058) was read and left alone on purpose, it writes and does not read stdin. FIX COMMITTED as cf90701, unverified: nothing ran on Windows, the throw timing (first read or end of input) was not observed, and the nodejs/node#35997 report is for Node 14, not 16. DECISION RULE for the next Windows node 16 job: the 91 EOF rows pass = the fix worked and the timeout row is read on its own; the same 91 rows fail with the same text = the guard is not reached, print exc.code and exc.message in both catch blocks; the rows fail with a different text = the throw comes on the first read, read that text.
RESULT of the node 16 fix (CI run 48192647820, sha 0bcd301, read from the saved Windows logs reports_dev/win-ledger-rows/r3-n16.log and r3-n20.log): windows-latest node 16 and node 20 both show 0 FAIL lines and 92 PASS / 0 FAIL / 1 SKIP in the parity step; the 'timeout: short deadline kills the sleep' row did not fail, so it was a consequence of the same stdin failure, not a second defect. The 12 /bin/bash skips print twice per log (24 lines), once per step. The guard comment in cmdrun.mjs ('on some Node versions') was left as written: CI now shows the guard is reached on Node 16 on Windows. The partial-pass line asked for in review is moot after a full pass. The card closes once the whole run is green; at this read only the macOS cmdrun unit suite was still running.

## Acceptance

- [x] The windows-latest node 16 job of a CI run on the pushed code shows 0 FAIL lines (met: run 48192647820, sha 0bcd301)
- [x] The other Windows, macOS and ubuntu cells of that run are green (met: run 48192647820 completed success)
