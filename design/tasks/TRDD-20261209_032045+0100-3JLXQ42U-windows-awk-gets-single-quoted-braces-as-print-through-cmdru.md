---
trdd-id: 3JLXQ42U
title: Windows awk gets single-quoted braces as print; through cmdrun, loss point not shown
column: backburner
status: tasked
created: 2026-12-09T03:20:45+0100
updated: 2026-12-09T03:20:45+0100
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

Observed (TRDD-2U56GG7S step 3, CI run 48210033890, all four Windows jobs, probe read in each log): the acceptance awk '{print;}' weak-but-real-acceptance.md run through cmdrun (gate mode) exited 1 with stderr 'awk: cmd. line:1: print; ... syntax error', i.e. awk received the program without its braces. Ledger mode also exited 1. NOT shown: whether cmdrun's Windows spawn path (Node child_process.spawn with argv, default Windows quoting) or the runner's awk runtime drops the braces. Why it matters: a user ledger that calls an MSYS or native tool with a single-quoted argument holding braces may fail on Windows. Open question, one cheap probe settles it: through cmdrun on a Windows runner run node -e with console.log(JSON.stringify(process.argv.slice(1))) and a single-quoted {print;} argument; if the braces survive, the loss is in awk; if not, it is in cmdrun's quoting. The fixture row 6 of tests/fixtures/weak-but-real-acceptance.md was replaced by a native node acceptance by the agent (the single-quote semicolon guard stays covered), so the brace case has NO test until this is settled. Python runtime not probed.

## Approval log

- 2026-12-09T03:20:45+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
