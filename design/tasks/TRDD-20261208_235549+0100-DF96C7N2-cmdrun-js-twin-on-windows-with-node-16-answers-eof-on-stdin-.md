---
trdd-id: DF96C7N2
title: cmdrun JS twin on Windows with node 16 answers EOF on stdin in all 92 parity rows
column: backburner
status: tasked
created: 2026-12-08T23:55:49+0100
updated: 2026-12-08T23:55:49+0100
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
