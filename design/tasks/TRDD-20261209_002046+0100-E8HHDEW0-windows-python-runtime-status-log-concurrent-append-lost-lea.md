---
trdd-id: E8HHDEW0
title: Windows python runtime status log concurrent append lost leaf-3 started once in run-tests
column: backburner
status: tasked
created: 2026-12-09T00:20:46+0100
updated: 2026-12-09T04:22:33+0100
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

## Findings 2026-12-09

Code reading (run 48184455690 is finished; nothing was run to test this): the failing test is tests/run-tests.mjs lines 359-372; it starts three gate_check.py --log processes at once and checks only the file text, not exit codes. The python append is append_status in scripts/lib/gates.py lines 2128-2177: it opens with os.O_WRONLY|os.O_APPEND|os.O_CREAT and takes NO file lock (update_dispatch in lib/dispatch.py does use with_file_lock). HYPOTHESIS, not measured: on Windows CPython's O_APPEND is the C runtime's emulation (seek to end, then write), not the OS append-data flag, so three processes writing at once can overwrite each other; Node uses the OS flag, which would explain why the node step passed. A second possible cause is the identity check after open raising OSError for one process (its exit code was never seen). Two readings fit one failure and one earlier pass; neither is shown. Next step to settle it: run the three-process case on Windows with exit codes and stderr printed, or rerun the failed job once for a second observation. Candidate fix, not applied: wrap the append in with_file_lock.
RERUN RESULT: attempt 2 of run 48184455690 (same sha ad4f0d0, jobs rerun with --failed) passed windows-latest node 20, so the status-log row failed once and passed on the rerun. Treated as a one-off with no cause shown. No lock fix applied: neither the append-overwrite reading nor the identity-check reading is supported, and a pass is not a fix. The card stays at backburner on purpose: it is not blocking, since the row passes on the same code; if the row fails again, print the three processes' exit codes and stderr first, then choose.
SAMPLE: the status-log row failed in 1 of 2 runs of the same sha (attempt 1 failed, attempt 2 passed). TRIGGER to leave backburner: the next red windows-latest node 20 cell that names this row; then first print the three processes' exit codes and stderr (no diagnostic print is added now: one failure and one pass do not justify code that exists only to explain it).
SAMPLE UPDATE: windows-latest node 20 passed in run 48192647820 (sha 0bcd301) as well: failed in 1 of 4 observed runs (attempt 1 of run 48184455690 failed; run 48183004401, attempt 2 and run 48192647820 passed). Also, the clause above that says Node uses the OS append flag is a belief, not checked.
SAMPLE UPDATE 2 (2026-12-09): the row failed AGAIN: CI run 48194189119 (sha c734417, a card-only commit), windows-latest node 24, line 1176 of reports_dev/win-ledger-rows/48194189119-147929526852.log: FAIL status log: appends, and appends survive concurrency. So it is not node 20 only and not tied to the code of one commit. Observed runs of this row on Windows: 48183004401 pass, 48184455690 attempt 1 fail and attempt 2 pass, 48192647820 pass, 48194189119 fail, 48203212720 pass (4 Windows jobs, none named this row); 2 failures in 6 observed runs, never in the same job twice. Which runtime step failed in 48194189119 is not read yet. The card's own plan was to print the three processes' exit codes and stderr when the row failed again; that trigger is met in substance (the second failure, a different node version), so a diagnostic-only change to tests/run-tests.mjs was made: on a missing line the failure message now carries each process's exit code and output. No fix to the append code is applied. Card stays backburner until that message shows a cause.
SAMPLE UPDATE 3 and recount (2026-12-09): run 48206089850 (sha dd9a2c8, the first run with the exit-code diagnostic) printed 'ok status log: appends, and appends survive concurrency' in all four Windows job logs (read). The unit of the earlier count was wrong: it mixed runs and attempts. Counted as attempts: 2 failed of 7 observed (48183004401 pass; 48184455690 attempt 1 fail, attempt 2 pass; 48192647820 pass; 48194189119 fail; 48203212720 pass; 48206089850 pass). Still no cause shown: the diagnostic exists but the row has not failed since it was added. The trigger of this card was written for node 20; the agent widened it to the node 24 failure as a conscious reading. The card stays backburner.

## SAMPLE UPDATE (2026-12-09)

ANOTHER FAILURE: run 48217715159 (sha 0eb9d37) Windows node 24, row 'status log: appends, and appends survive concurrency' failed (log reports_dev/win-ledger-rows/48217715159-148009717075.log lines 1219-1226): leaf-1 and leaf-2 exited 0 with 'appended to ...status.log' output, the log shows 'leaf-1 started' and 'leaf-2 started' and then an empty line, 18/19 passed. The other three Windows node jobs and the Windows cmdrun suite were green in the same run. This run added no code near that row (the only code change since a92e330 is the two F9b probe rows). The earlier tally on this card is not recounted here. A rerun of the failed job was started (attempt 2); its result goes on this card.

## RERUN RESULT (2026-12-09)

Run 48217715159 attempt 2 (rerun of the failed Windows node 24 job only): the job passed (job 148013141064, started 2026-12-09T03:09:40Z, completed 03:13:34Z, success; the run-level watcher printed DONE attempt 2 conclusion success). The row's own PASS line in the attempt-2 log was NOT read, so the pass is by job conclusion. The row is intermittent on Windows node 24: red in attempt 1, green on rerun, with no code change near it.

## SAMPLE UPDATE 4 and PROPOSAL (2026-12-09)

THIRD CI OBSERVATION WITH THE DIAGNOSTIC, AND IT DISCRIMINATES: run 48219487156 (sha b555c73, a CARD-ONLY push, no code change) windows-latest node 20 failed this row (log reports_dev/win-ledger-rows/48219487156-148015694723.log lines 1222-1230). The failure message prints all three leaf processes: leaf-1, leaf-2 and leaf-3 each EXIT 0 and each printed 'appended to ...status.log', yet the file lacks the line 'leaf-1 started' (it holds leaf-3 started and leaf-2 started). So three writers reported success and one line is missing: a LOST WRITE. The earlier second reading on this card (the identity check after open raising OSError for one process, a non-zero exit) is REFUTED for this sample. Also the earlier failure of run 48217715159 (Windows node 24) showed leaf-1 and leaf-2 started and a missing third line; its exit codes were cut in my read and not re-read. The row has now failed on Windows node 20 and node 24 in attempt 1 of runs with no code change near it. CODE READ (gates.py append_status, lines 2128-2177): it opens with O_WRONLY|O_APPEND|O_CREAT and takes NO lock before os.write; with_file_lock(root, target, fn, timeout_ms=30000) exists in the same module (line 2001) and update_dispatch and the lease code use it. HYPOTHESIS, NOT SHOWN: on Windows the CPython/CRT O_APPEND is an emulation (seek to end, then write), not an atomic append, so concurrent writers can overwrite each other; the JS oracle uses Node's append open, which would explain why only the Python runtime steps fail. NOT checked: how the oracle's appendStatus opens the file. PROPOSAL (not applied, no code changed): wrap the write section of append_status in with_file_lock so the seek-and-write is serialized, record it as a Python-runtime deviation from the oracle in the code comment, keep the existing row as the regression row, and watch the Windows jobs of the next several runs (a flake that stops is statistical evidence only). WHAT IT COSTS: a lock file next to the status log on each append and a 30 s lock wait bound; whether lock timeouts need a distinct error is open. Needs a worker with exact line ranges and the full suite before the push; this is product code, so the proposal is for the reviews and the user to veto first.
