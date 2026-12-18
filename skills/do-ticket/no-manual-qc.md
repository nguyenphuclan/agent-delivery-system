# Test as if there is no QC — the agent's run must be enough on its own

**Why:** the team is moving to "dev + agent test, QC may be cut". QC may still test today, but the agent tests
as if it were gone, and the dev + agent answer for any bug that reaches production. Config:
`projects.<active>.manual_qc: none` means **test as if none** — it does not claim QC is gone. A bug QC or a
customer finds after our tests is an **escaped** bug.

**Read this when** `manual_qc: none`. Phase 8 (`test-cases`), 12/13 (after `implement`), 15 / 15.1
(running the cases) and the end-of-ticket report point here.

## The one rule

> **Act as if nobody tests after you. A case you did not run counts as a case nobody ran.**
> "QC will check it", "manual test only", "low risk, skip" are not reasons. QC finding nothing is the measure. Time is not a reason to
> drop a case.

Nobody can prove 100% coverage. What we CAN do: build the case list from fixed sources that can be checked,
have a second tester who did not write the list, prove the tests catch bugs, run them for real, and learn from
every bug that gets through (`_shared/bug-ledger-protocol.md`).

## What changes elsewhere

| Place | Was | Now |
|---|---|---|
| A test-case strategy that shrinks the list (risk-weighted, smoke-only) | smaller list for review speed | **not allowed.** Use `exhaustive` (or the bugfix / refactor strategy plus every source below) |
| A case "only QC can test by hand" (backfill SQL, CDC / export, GUI, another team's system) | left to QC | find a way: a read-only SQL check, read the export file, Chrome (`mcp__claude-in-chrome__*`), a call to the mock. No way at all → `NOT RUN` with exact steps for the dev; it is an owner-approved SKIP or it blocks G-TC |
| End-of-ticket report | (none) | its first lines: "**What the agent did NOT test, and who runs it**" |
| Knowledge checkpoint K4 | "misses found by CI, review, QC" | "… by CI, review, the dev or the PO on TEST / ACC, PROD" |

## A. Case sources — every source answered in `test-cases.md`

`test-cases.md` gets a `## Case sources` table, one row per source id below. The verdict cell starts with
`covered → TC-…` or `n/a — <reason, ≥ 3 words>`. Column order: **`| Id | Verdict | Source |`** — the checker reads
the verdict from column 2, so `| Id | Source | Verdict |` reads as all unanswered.
`check_artifacts.py … pre-commit` blocks on a missing id
(`case-sources`). Thinking up cases from memory misses whole classes; a fixed list does not.

| Id | Source | One case per … |
|---|---|---|
| `CS-1` | requirements | AC × {happy, edge, negative}; every "must not / cannot / reject when" has a negative case |
| `CS-2` | variant matrix | non-empty cell (every role, type and owner variant of the domain — `## Variant matrix`, G-MATRIX) |
| `CS-3` | blast radius | caller of the changed code in `blast-radius.md`: "still works as before" (or "changes as intended") |
| `CS-4` | data edges | null · empty list · one item · max length / max count · zero and negative numbers · duplicates · special characters and diacritics · whitespace |
| `CS-5` | time edges | timezone (UTC vs the user's zone) · day and month boundary · DST change · weekend / holiday when working days count · past and future dates |
| `CS-6` | state + access | every status the record can be in when the action runs · each role that can and cannot do it · the record of another tenant / party |
| `CS-7` | existing data | records made before this change (old rule, missing new field) · a migration or backfill run twice (idempotent: safe to run twice) |
| `CS-8` | concurrency + retry | the same action twice fast · a message that arrives twice or late · a failed call to another service, then retry |
| `CS-9` | outside contracts | each field sent to or read from another team's API / queue / export: name, format, null, timezone |
| `CS-10` | screens | each changed screen at a wide and a narrow width: layout (measure each row at both widths; a crooked row is a FAIL), labels, empty state, error message |
| `CS-11` | lessons + traps | every lesson from escaped bugs whose `when` fits this ticket, and every trap id (G-TRAPS) |
| `CS-12` | full flow | each in-scope row's E2E case, entered the way a user enters it (G-E2E) |

## B. The blind tester — two passes, it never sees our list

A fresh subagent plays the QC who would have tested this ticket. It does **not** get `test-cases.md`, the
plan, or this chat — a tester who reads our list only checks our list.

- **Pass 1 — end of 8.7.** A fresh subagent. Give it: the ticket text + all comments, `requirements-analysis.md`,
  the `blast-radius.md` caller list, and the "Case sources" table above (ids + sources only). Ask it to write
  the test cases it would run, as one-line titles with the source id.
- **Pass 2 — after Phase 13 (`completeness-audit`), before 13.5.** Run it on **`fable` · `high`**
  (`model-routing.md`): another model has other blind spots. Give it: the ticket text + the full diff
  (`git diff <base>...HEAD` per repo). Ask: which branches, conditions, error paths and data shapes in this
  diff would you test? Which change could break something the ticket does not mention?

Then compare its list with `test-cases.md` (by meaning, not by title). Each case it has and we do not →
add it to `test-cases.md` (cite `blind-1` / `blind-2`) or write why it is not a real case. Record in
`test-evidence/blind-cases.md`:

```markdown
## Pass 1 — <date>
Blind cases: 23. Already covered: 19. Missing cases added: 3 (TC-31, TC-32, TC-33). Rejected: 1 (B-14: <reason>).
## Pass 2 — <date>
Blind cases: 17. Already covered: 15. Missing cases added: 2 (TC-34, TC-35). Rejected: 0.
```

`check_artifacts.py … pre-commit` checks both sections and their "Missing cases added:" line (`blind-cases`).
A pass that finds missing cases is the system working. Count them in `run-telemetry.yaml`
(`blind_cases: {pass1_added, pass2_added}`) — a ticket where pass 2 adds many means pass 1 or the sources
are weak; `/learn` reads it.

Skipped for `doc-only` and `spike` only. `bugfix-small` / `hotfix`: pass 2 only (the diff is the risk).

## C. Proof that the tests catch bugs

For each core rule the ticket adds or changes (a calculation, a condition that blocks or allows, a mapping):
break it once on purpose (flip the condition, change a boundary, return the old value), run its tests, see
at least one go red, then restore. Write one line per mutant in `tc-results.md` under `## Mutants`:
`M-1 | <method> | <what was broken> | caught by TC-07`. A mutant nobody catches → a missing case: add it.
This is how a test that always passes (a fake test) gets caught.

## D. Run for real, report three words only

- API and DB on the local stack (Phase 15), the E2E track locally (15.1) and on TEST after deploy (Phase 23),
  screens through Chrome with layout checks.
- Every case ends as **PASS**, **FAIL** or **NOT RUN**. No "should be fine", no "covered by the unit test"
  for an E2E case (a shortcut = PARTIAL = not PASS, as in G-E2E).
- **Every FAIL caused by product code is a bug**: write it in the bug ledger before you fix it
  (`_shared/bug-ledger-protocol.md`). A FAIL caused by test data or setup is not a bug; fix the test and say so
  in the row.
- `NOT RUN` → the end-of-ticket report lists it with exact steps for the dev. It needs the owner's approved SKIP to pass
  G-TC — an approved SKIP means **the dev runs it by hand**, not "nobody".
