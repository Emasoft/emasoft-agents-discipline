---
trdd-id: 3JLXQ42U
title: Windows awk gets single-quoted braces as print; through cmdrun, loss point not shown
column: backburner
status: tasked
created: 2026-12-09T03:20:45+0100
updated: 2026-12-09T04:52:47+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-09T03:20:45+0100
---

# Windows awk gets single-quoted braces as print; through cmdrun, loss point not shown

Observed (TRDD-2U56GG7S step 3, CI run 48210033890, all four Windows jobs, probe read in each log): the acceptance awk '{print;}' weak-but-real-acceptance.md run through cmdrun (gate mode) exited 1 with stderr 'awk: cmd. line:1: print; ... syntax error', i.e. awk received the program without its braces. Ledger mode also exited 1. NOT shown: whether cmdrun's Windows spawn path (Node child_process.spawn with argv, default Windows quoting) or the runner's awk runtime drops the braces. Why it matters: a user ledger that calls an MSYS or native tool with a single-quoted argument holding braces may fail on Windows. Open question, one cheap probe settles it: through cmdrun on a Windows runner run node -e with console.log(JSON.stringify(process.argv.slice(1))) and a single-quoted {print;} argument; if the braces survive to a native Python child, awk or the MSYS runtime dropping them is INFERRED, not shown (see the F9b append below); if they do not survive, the loss is in cmdrun's quoting. The fixture row 6 of tests/fixtures/weak-but-real-acceptance.md was replaced by a native node acceptance by the agent (the single-quote semicolon guard stays covered), so the brace case has NO test until this is settled. Python runtime not probed.

## Approval log

- 2026-12-09T03:20:45+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## F9b rows added (2026-12-09)

Probe rows committed locally as 6e9d246, NOT pushed: cmdrun_tests.py F9b (drives cmdrun.py only, passed locally, stdout {print;}) and cmdrun_parity.mjs (drives BOTH twins, passed locally in the 101-row suite). They use Python's argv parser, not awk and not an MSYS tool. Reading of a later Windows result: red names the twin that drops the braces (a real cmdrun defect); green shows cmdrun passes braces to a native Python child, so awk (or the MSYS runtime) dropping them is INFERRED, not shown. Follow-up not done: a report-only leg sending the same argument to an MSYS tool such as printf if it resolves to Git's usr/bin, and a run with MSYS=noglob in the child env (from the advisor's recall, a check, not a fact).

## F9b RESULT (2026-12-09)

RUN 48217715159 (sha 0eb9d37), Windows node 24 log read (reports_dev/win-ledger-rows/48217715159-148009717075.log): BOTH F9b rows PASS. cmdrun_tests.py (Python oracle, line 938): status 0, stdout {print;} followed by CRLF, so the braces reach a native Python child intact through cmdrun.py on Windows. cmdrun_parity.mjs (both twins, line 1134): PASS, so cmdrun.mjs passes them too. The other three Windows logs were not read (their jobs are green). READING: cmdrun, both twins, is NOT dropping single-quoted braces for a native Python child; that the Windows awk (or the MSYS runtime that parses its own command line) dropped them in run 48210033890 is therefore the leading explanation, INFERRED and NOT shown: no MSYS-tool leg ran. The follow-up leg (same argument to printf or another Git usr/bin tool, and MSYS=noglob in the child env) is still not done and is the only thing that would show it. Consequence if the inference holds: a user ledger acceptance that passes braces to an MSYS tool on Windows can fail whatever cmdrun does; a docs note on that limit, not a cmdrun change, would be the remedy. No code change made. The row 6 swap decision still awaits the user.

## DECISION STATUS (2026-12-09)

The swap of weak-but-real row 6 in tests/fixtures/weak-but-real-acceptance.md to node -e 'process.exit(0);' was MY OWN decision (the awk form drops single-quoted braces; that awk drops them is inferred, the MSYS leg was not run). The user has NOT ratified it. It stays in force until the user answers; reverse it if the user says so.
