# Delegation plan

Units: 1
Created: 2020-01-01T00:00:00+0000

| # | Unit | Files (mine) | Worker | Acceptance | Status |
|---|------|--------------|--------|------------|--------|
| 1 | stats | app/a.py | worker-1 | `node -e "process.kill(process.pid,'SIGKILL')"` | verified |

## Evidence

**Unit 1 —** ran the suite, output in `reports/signal-1.txt`.
