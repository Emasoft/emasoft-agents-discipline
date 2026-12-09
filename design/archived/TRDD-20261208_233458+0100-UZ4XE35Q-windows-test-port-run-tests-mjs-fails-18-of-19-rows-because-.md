---
trdd-id: UZ4XE35Q
title: Windows test-port run-tests.mjs fails 18 of 19 rows because the gate-check root path is doubled on win32
column: complete
status: archived
created: 2026-12-08T23:34:58+0100
updated: 2026-12-09T01:13:31+0100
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
- 2026-12-09T01:13:31+0100 — COMPLETE by main-agent@agents-discipline. CI run 48192647820 (sha 0bcd301) completed success on every cell; 6XRW2V75 closes with the /bin/bash skips still in place until step 3 of TRDD-2U56GG7S.

## Findings 2026-12-08

CAUSE READ IN CODE (lib/gates.py js_resolve, lines 1038-1071): the port's js_resolve emulates POSIX path.resolve only; it treats a segment as absolute when segment[0] == '/', so on win32 a root like C:\Users\RUNNER~1\... is not absolute, os.getcwd() is prepended with '/', and gate_check.py main (line ~432, root = js_resolve(opt.get('root') or os.getcwd())) hands as_directory a path of the form <cwd>/<root>, which stat rejects with EINVAL. That matches the log text (the temp path appears twice, joined by a forward slash). The JS oracle uses node's own resolve, which is win32-aware. Scope not yet checked: every other js_resolve and js_relative caller on win32, and whether the other 17 FAIL rows (run 48174772025, node 20) all show this error: the last two rows read in the log showed different messages (a lease claim and an ENOENT on status.log), which may be downstream of the same root. Workflow facts read: node 22.14.0 job runs only npm test (no test:port), which is why it is green; macos node 16 and 20 jobs ran exactly 15 minutes with no steps recorded and were cancelled (the 15-minute timeout), cause unread, fail-fast is false so they were not cancelled by a sibling. Planned fix: a win32 branch in js_resolve using ntpath-style resolution (os.path.abspath of os.path.join on nt), POSIX behavior unchanged.
FIX COMMITTED (js_resolve nt branch, worker a01842d4d18e3c091, diff +5/-0). Wording corrections after review: the cause is read in code and consistent with the log text, unverified on Windows. Caller audit done by tldr references: js_relative has one caller outside scripts/, tests/path_api_drive.py:68, which only tests/path-api-diff.sh (a bash suite CI skips on Windows) invokes and package.json test:port does not list, so no Windows job found reaches it (it still assumes a single leading slash, so it would be wrong on win32 backslash paths if ever reached); js_resolve callers (gate_check.py 434, 438, 629, 630, 660, 720, 728, 854, 909, 1438; gates.py 1088-1089) use the result as an OS path or as an identity string that the JS oracle builds with node win32 resolve, so backslash output is the expected shape. Docstring conflict: the docstring says abspath(join(...)) is not a stand-in for resolve; that holds for POSIX, the nt branch is deliberately that construction. Expected next failure: the python-runtime ledger step (ledger_check.py hardcodes /bin/bash) once run-tests.mjs passes, plus any of the 17 other rows with a different message (lease claim, status.log ENOENT). macos node 16 and 20 cancelled after exactly 15 minutes with no recorded steps: consistent with the timeout, not confirmed.
RESULT of the js_resolve fix (run 48179978530, b98e744; windows node 20 and 24 logs read, node 16 summary lines read): the doubled --root error is gone. In test:port, run-tests 19/19, dispatch-tests 21/21 pass on node 20 and 24; lint-tests now fails 28/29 with ONE row: 'lint: JSON escapes terminal data while retaining pretty parseable output' expects /^\{\n  "ok": true,/ but the python lint printed CRLF line endings ('{\r\n  "ok": true,...'), i.e. Python text-mode stdout translating \n to \r\n on win32 while the node oracle writes \n. The python-runtime ledger-tests step (ledger_check.py, /bin/bash) never ran because lint-tests failed before it in the chain. Next: make the python lint JSON writer emit \n on win32 (binary stdout or newline=''), then expect the ledger step to fail next and need the same needsBinBash skip under AD_RUNTIME=python. Still unread: run-tests.mjs cwd handling (not needed, the fix cleared the symptom), CASES of path_api_drive.py.

## Findings 2026-12-09

CRLF FIX COMMITTED (jsapi.py force_utf8_streams, reconfigure newline LF; worker afb9bacc33ed80428). Cause: read in code (gate_lint.py print(output) at 318 on text-mode stdout) and consistent with the logged \r\n; unverified on Windows. POSIX od -c check by the worker shows no change. SUPERSEDED by the RECONCILIATION line below (expectation unverified until a Windows log shows it). Named expected next failure: the python-runtime ledger-tests step (AD_RUNTIME=python, ledger_check.py hardcodes /bin/bash at 1080 and 1099) (retracted: it said the step needs its own skip), because the lint fix only lets the chain reach it. Open and rejected-for-now items, each with a reason: (1) js_resolve regression row in tests/python-lib-checks.py, deferred: a win32-only row cannot run on this host, a POSIX row adds little; (2) docstring sentence for the nt branch, deferred to the next touch of gates.py; (3) CASES table of tests/path_api_drive.py unread: the driver is reached only by the bash diff suite CI skips on Windows; (4) squash of the pushed card commits: waived on purpose, a squash needs a force-push on a shared proof branch and the owner has not been asked; (5) push plan: edde2a7 and ba7afb8 plus this fix go to the winproof branch together.
RECONCILIATION: the python-runtime ledger step runs tests/ledger-tests.mjs under AD_RUNTIME=python; its needsBinBash gate (const noBinBash, win32 and no /bin/bash, no AD_RUNTIME term) is therefore EXPECTED to skip the same 11 groups there, so no second skip should be needed; this replaces the line above saying the step needs its own skip. If the next run still fails in that step, read its FAIL lines before adding anything. Squash waiver is the agent's own call (no owner ruling asked). Full suite was not run before the push (single files only), the push is the test on the proof branch.

## Acceptance

- [x] The windows-latest test:port steps (run-tests, dispatch-tests, lint-tests) pass on node 20 and 24 (met: run 48192647820)
- [x] The CI run for the final sha is fully green (met: run 48192647820, sha 0bcd301)
