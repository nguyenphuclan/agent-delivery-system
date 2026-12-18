---
name: bug-ledger-protocol
description: One place for every bug - the ones the agent's own tests find (local, TEST) and the ones found after them (QC, the dev or the PO on TEST / ACC, PR review, PROD). Write the row in the same turn the bug shows up, before the fix, so no bug is forgotten. Escaped bugs become a missing test case, then a lesson or a trap with a gate. The retro step reads the open rows.
---

# Bug ledger — write it down the moment it shows up

Every bug the agent's own tests find on local or TEST, and every bug anyone reports after the test step on
any environment, goes into one place right away, so the skills improve over time and nothing is forgotten.
Test as if there were no QC (`do-ticket/no-manual-qc.md`): every bug QC or a customer finds is an escaped row,
and the escaped count is how you learn whether the agent can be trusted without QC.

## Where

- **Project ledger** — `<output_dir>/<bug_ledger>` (`projects.<active>.bug_ledger`, e.g. `knowledge_bug_ledger.md`).
  Several sessions write it at once: append through the lock, never read-then-rewrite:
  ```python
  import os, sys; sys.path.insert(0, os.path.expanduser("~/.claude/skills/_shared/tools"))
  from shared_store import append_lines, rewrite
  append_lines(LEDGER, ["| BUG-20261215-1 | ... |"], label="do-ticket")   # add a row
  rewrite(LEDGER, lambda text: text.replace(old_row, new_row), label="learn")  # update a row (lesson id)
  ```
- **Ticket copy** — `{ticket_dir}/test-evidence/bug-log.md`: the same rows for this ticket, or the one line
  `No bugs found by tests on <date>.` The `done` gate checks it (`bug-log`).

## When — the same turn, before the fix

| Trigger | Found by |
|---|---|
| A test the agent runs (unit, integration, API, E2E, GUI) FAILs because of **product code**, on local or TEST | `agent-local` / `agent-test` |
| The owner, a dev, QC, the PO or a customer reports a bug after the agent's test step — on TEST, ACC, in a PR review, in a demo | `owner-test` / `owner-acc` / `qc-test` / `qc-acc` / `customer-acc` / `review` / `po` |
| A bug on PROD that traces back to a ticket we did | `prod` |

**The bug the ticket itself is about is not a row** — it is the work, not a bug our tests found. Exception: it
traces back to a ticket we did (then it is a `prod` / escaped row on that ticket). Example: PROJ-11948 fixed a
half-update that another team's change had left a year before: no row.

The row comes first, the fix second. Root cause not known yet → write `cause: unknown` and update the row when
it is. A FAIL caused only by test data, setup or a flaky environment is **not** a bug — no row; say so in the
test result.

A bug report in chat ("this is broken on TEST…", "that is wrong", a screenshot of a wrong value) is a trigger even when no
skill is running. Write the row, then start the fix.

## Row shape

```markdown
| Id | Date | Ticket | Found by | Env | What went wrong (one line, product words) | Caught by our tests? | Why missed | Lesson |
|---|---|---|---|---|---|---|---|---|
| BUG-20261215-1 | 2026-12-15 | PROJ-11700 | agent-local | local | Window end ignores the holiday list | yes — TC-12 | — | — |
| BUG-20261216-1 | 2026-12-16 | PROJ-11700 | owner-test | TEST | Export shows UTC time, screen shows local time | **no — escaped** | no-case | pending |
```

- **Caught by our tests?** `yes — <TC id>` when the agent's own test found it before handover. `no — escaped`
  when anyone else found it after the agent said the tests passed.
- **Why missed** (escaped rows only), one word:
  `no-case` (no test case existed) · `wrong-data` (the case ran on data that hid the bug) · `not-run` (the case
  existed and was not run, or was NOT RUN / SKIP) · `shortcut` (PARTIAL taken as PASS) · `wrong-expect` (the
  test expected the wrong thing) · `env-only` (only TEST / ACC data or config shows it) · `spec-gap` (nobody
  knew the rule — a PO question that was never asked).
- **Lesson**: `pending` until it is turned into something that runs — a lesson id, a trap id, a case-source
  row, or a gate. `n/a — <reason>` only for a one-off with no pattern (≥ 3 words).

## What happens to an escaped bug

1. **In the same ticket** (a follow-up fix stays in the ticket it belongs to): add the missing case to
   `test-cases.md`, see it FAIL on the old code, fix, see it PASS. Red first, green after.
2. **Then the lesson** — your retro step (e.g. `/learn`) does this, or the session itself if it has time: write
   the general case pattern into the lessons list your test-case step reads. A pattern that hit twice, or any
   `prod` row, gets `gated_as:` a trap id in the project trap file, so G-TRAPS checks it on every ticket.
   Put the id in the row's Lesson cell.
3. **`spec-gap`** → also a K2 knowledge write (the rule goes into the docs) and a look at why the PO question
   was not asked (`_shared/po-questions-protocol.md`).

## Measure

The retro step counts, per week: bugs caught by our tests, bugs escaped, escaped by "why missed", and rows still
`pending`. The trend says whether agent testing is getting better. A `pending` row older than 7 days is a
finding in the next retro.
