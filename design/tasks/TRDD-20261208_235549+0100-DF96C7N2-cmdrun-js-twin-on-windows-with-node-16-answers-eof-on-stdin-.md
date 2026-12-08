---
trdd-id: DF96C7N2
title: cmdrun JS twin on Windows with node 16 answers EOF on stdin in all 92 parity rows
column: backburner
status: tasked
created: 2026-12-08T23:55:49+0100
updated: 2026-12-09T00:42:02+0100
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

## Findings 2026-12-09

Code reading (nothing run): the JS answer on node 16 Windows is 'invalid request: EOF: end of file, read', which is libuv's UV_EOF text from a read call. scripts/lib/cmdrun.mjs has two synchronous stdin loops, readAllStdin (lines 2707-2747) and readlineSyncOneLine (lines 2266-2304). Each calls fs.readSync(0, ...) and handles only EAGAIN/EWOULDBLOCK in the catch, then rethrows; end of input is recognised only as n === 0. HYPOTHESIS, not measured: on this Node version and platform readSync on a pipe throws an error with code 'EOF' at end of input instead of returning 0, so every request fails after its data was read. Node 20 and 24 on Windows pass the same rows, consistent with a version difference. Candidate fix, not applied: in both catch blocks treat exc.code === 'EOF' as n = 0 (break). The one node 16 row that does not carry the EOF text ('timeout: short deadline kills the sleep', py timed_out true, js false) is not shown to share this cause.
