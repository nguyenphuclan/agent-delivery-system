# scan-init: the git history of a repo that is new to you

For a repo that is new to you. Run from the repo root. Answer in the chat with today's date: fragile files, reverts, key people. Save no report.

## Git history

The git log is the most honest record of what actually breaks. Trouble commits, reverts,
and hotfix patches reveal the real fragile areas — better than any wiki page.

```bash
# 1a. Trouble commits — areas that needed emergency fixes or workarounds
git log --all --oneline -i --grep="fix\|hotfix\|revert\|workaround\|hack\|broken\|regression\|urgent\|temp fix\|quick fix\|bandaid\|patch"

# 1b. Explicit reverts — things that were merged and then had to be undone
git log --all --oneline --grep="^Revert"

# 1c. Most-changed files — high churn = complex, fragile, or contested code
git log --all --pretty=format: --name-only | grep -v "^$" | sort | uniq -c | sort -rn | head -n 30

# 1d. Top contributors overall and by area
git shortlog -sn --all | head -n 20
git log --all --format="%an" -- "src/api/" | sort | uniq -c | sort -rn | head -n 5  # repeat for each key dir
```

Interpret the results:
- Files appearing in multiple fix/hotfix commits → known fragile areas
- Files that were reverted → known landmines
- Directories dominated by 1 contributor → single point of failure / key person

## What the result is worth

A gotcha that is still true a year from now belongs in the project's living knowledge, recorded at repo + durable-surface level — not left buried in a dated archaeology report where it will be read as stale.
