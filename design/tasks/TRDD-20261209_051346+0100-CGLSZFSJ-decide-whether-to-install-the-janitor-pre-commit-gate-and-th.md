---
trdd-id: CGLSZFSJ
title: Decide whether to install the janitor pre-commit gate and the credential gitignore rules
column: approval
status: tasked
created: 2026-12-09T05:13:46+0100
updated: 2026-12-09T05:23:59+0100
current-owner: main-agent@agents-discipline
created-by: main-agent@agents-discipline
task-type: infra
min-approval-requirement: none
assignee: main-agent@agents-discipline
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@agents-discipline
approval-datetime: 2026-12-09T05:13:46+0100
---

# Decide whether to install the janitor pre-commit gate and the credential gitignore rules

The janitor hook reports that the pre-commit gate (secret shield plus UBS) is missing in this repository and that .gitignore lacks id_rsa*, *.pem and *.key, and asks the main agent to spawn one repair agent (shield_hook.py ensure, gitignore_guard.py ensure, commit .gitignore by name, local only, never push). NOT DONE. WHAT WOULD CHANGE: a git pre-commit hook would be installed in this repository, so every later commit runs the secret shield and UBS. UBS reports a critical finding on skills/agents-discipline/tests/append_race_drive.py (taint false positive, waived on card 6AWQN4H0 WAIVER 2) and on tests/cmdrun_tests.py (mktemp, waived), so with the gate installed those commits may be blocked until the findings are waived in the scanner's own allowlist, which the repair prompt forbids editing; that blocking was not run and is not shown. DECISION FOR THE USER: spawn the repair agent as the hook asks, or install only the .gitignore rules, or neither. Until answered nothing changes. The earlier session note to ask first cannot be quoted from the visible record.

## Approval log

- 2026-12-09T05:13:46+0100 — MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## NOTE on the approval log and the author (2026-12-09)

The Approval log line 'MANDATE issued by main-agent@agents-discipline (min-approval-requirement: none). Pre-approved ... No approval request was sent.' is trddgrep's own boilerplate for a card created with no approver requirement. It is NOT the user's decision and it does NOT authorize installing the gate: the choice stays OPEN until the user answers. The author string main-agent@agents-discipline is PROVISIONAL: the project id was guessed from the folder name and trddgrep warned that design/requirements/PRRD.md is absent.
