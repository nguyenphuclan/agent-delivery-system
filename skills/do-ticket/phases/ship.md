# do-ticket — ship part

Phase procedure for phases 18 `ci-check` to 23 `done`. The router is `../SKILL.md`: trigger, state files, the phase list, the
generic phase loop, gates and rules. Inputs and outputs of each phase are in `../phase-contracts.yaml`.
A bare file name here (`run-telemetry-schema.md`, `failure-modes.yaml`, …) is a do-ticket companion file in
`~/.claude/skills/do-ticket/`.

## Phase 18 — `ci-check`
Because push-code (17) already ran the SonarAnalyzer rules + new-code coverage locally and gated on them, CI Sonar should not discover *those* late. **It is still the only check for duplication on new code, for CONDITION coverage and for the server-side quality gate**, so this phase is a real gate, not a formality: ask pass / not applicable / fail. On fail → FM-CI-FAILURE classify code vs env. If CI Sonar diverges from the local gate (e.g. new-code baseline mismatch — see `push-code/sonar-local-gate.md`), treat it as a signal to reconcile the local scan, not just re-push.

On a CI failure: read the failing check's log, fix, run the push-code gate for the repo you touched, commit a
NEW commit (no amend, no force push on a pushed branch), push.

**With auto-fix on (Phase 21 turns it on), CI news arrives as an event from your tool — never poll CI**
(`gh pr checks` in a loop, a cron job, a loop command). Each event runs one round of § Auto-fix rounds
(Phase 22). No word from the user is needed when they wrote a standing approval for it in their own
`CLAUDE.md`. Without that approval, ask before the push as usual.

**A red check that is also red on `origin/<base>` is not ours.** Before you touch code for a red check, look at
the same check on the base: `gh run list --repo <o>/<r> --branch <base> --workflow "<workflow name>" -L 3`.
Red there too → do not fix it, do not count a round. Add it once to the user report and to the PR summary as
`red on <base> too, not from this ticket: <check>`. Later events for the same check get no new note.

**CI Sonar counts CONDITIONS, the local gate counts LINES (FM-SONAR-LOCAL-CI-DIVERGE).** One PR read 85.7%
locally (18/21 lines) and 70.7% in CI (16 of 38 conditions uncovered: every `?.`, `??` and ternary on a new
line). Do not guess. Ask the server which conditions are missing (`api/sources/lines?...&pullRequest=<n>` →
`conditions` / `coveredConditions`), then add one test per missing branch.

**Shared lib first, consumers after.** When the ticket changes a shared library that other services consume
as a package, consumer CI may NOT build against the shared PR. If consumer workflows install the shared
package with no pinned version, they compile against the newest package published from the shared repo's
main branch — while locally a `ProjectReference` uses the shared branch on disk. Three cases:
1. *Compatible change* (consumers only stop using removed members): consumer CI is green against the OLD
   package. It never built against the NEW one. After the shared PR merges and its `<Version>` is published
   (shared main-branch build green), re-run each consumer's CI once (`gh run rerun <id>`) BEFORE the consumer
   merges.
2. *Consumer needs a new shared API*: consumer CI is red (`CS0117` / `CS1061` / `CS0246` naming a member that
   exists only in the open shared PR). That is "waiting for shared", NOT a defect: change no code, do not
   "fix" it, note it on the PR. After shared is merged + published, `gh run rerun --failed`.
3. *Version collision* (another ticket bumps the shared package first): the shared PR gets a conflict ->
   merge `origin/<base_branch>` into the branch (merge commit, no force push), set `<Version>` = base + 1
   (FM-SHARED-VERSION-COLLISION), run the push-code gate, push.
Nothing re-runs consumer CI when a PR in another repo merges. The trigger for cases 1 and 2 is the shared PR
merging — then check the package is published and re-run consumer CI.

## Phase 19 — `invariant-encoded`
Skipped if `invariant-scope` (7) was skipped. Gaps warned, not blocked.

## Phase 20 — `qa-checklist`
Skipped for `refactor`, `hotfix`, `doc-only`, `migration-only`, `spike`.

## Phase 21 — `pr-ready`
**Update cycle handling:** if `state.pr_count > 0` → check if PR already exists for this branch (`gh pr view` or equivalent). If yes → `gh pr edit` to update description, not create. If no (PR was closed/merged) → confirm base branch is current before `gh pr create`.

**Before the PR description is written:** `python _shared/tools/check_artifacts.py {ticket_dir} pr --type <ticket_type>`.
Exit 2 = `plan.md` or `implement-summary.md` (the two files the description is built from) is missing or
empty — produce it first. If the tool cannot run, open both by hand and check they exist and describe this change.

**G-E2E first (SKILL.md phase list).** The same `pr` gate checks it: every in-scope E2E case has a `local` row
that is `PASS`, an owner-approved `SKIP` or an owner-approved `PARTIAL — <missing leg>` in
`test-evidence/e2e/e2e-results.md`, and the variant matrix in `test-cases.md` has no empty cell. An unapproved
`PARTIAL` blocks (exit 2). With `e2e_env: test-only` (approved at `plan`) no local row is needed; the PR
description says the E2E runs on TEST after deploy. The PR description lists each E2E case with its result
and the entry points used. Prose here is not the gate.

Show generated PR description → wait for explicit user `y/n` before `gh pr create` / `gh pr edit`.

**After the PRs exist — turn on auto-fix (optional).** Only when your tool can watch a PR and wake this session
on its events (a red check, a review comment, a merge conflict). Do it right after `gh pr create`, in the SAME
session that opened the PRs: events wake only the session the PR is bound to.
1. `gh auth status` → the active account must be the one that opened the PR. Tools of this kind usually watch
   only a PR that the active account opened, on a repo it can push to.
2. The PR's repo must be a git remote of one of the session's folders (the exact checkout, not a parent folder).
   Check this before `gh pr create`; add the folder to the session if it is missing.
3. Turn the watcher on, with auto-fix and comment handling, for EVERY PR of the ticket. Read it back.
   Write `auto_fix: {<pr url>: on, rounds: 0}` in `ticket-state.yaml`. From now on phases 18 and 22 run on
   events, not on polling.
4. It cannot be turned on → write `auto_fix: {<pr url>: off}`, tell the user once in one line why, and say how
   they can start the watcher by hand. The user checks CI until then.

Merge, auto-merge, PROD checks and the ticket status stay the user's call. Auto-fix only fixes and pushes to the
PR branch. Do not end or archive this session after the PRs open while auto-fix is on: it is the session the
events wake (router § Sessions S3).

> **Windows note:** if `gh` not in PATH, fall back: `powershell -Command "& 'C:\Program Files\GitHub CLI\gh.exe' pr create ..."`.

## Phase 22 — `pr-review`
On reviewer comments → invoke `handle-pr-review`:
- SPLIT-REQUEST → write `split-plan.md`, increment `pr_count`, guide split.
- MUST-FIX → write `update-implement.md` → re-run the implementation chain in update mode: phases 9 (`plan`) → 10 (`unit-tests`) → 11 (`implement`) → 12 (`regression`) → 13 (`completeness-audit`) → 13.5 (`code-quality-review`) → 14 (`env-gate`) → 15 (`api-test`) → 16 (`commit`) → 17 (`pre-push`) → 18 (`ci-check`) → 19 (`invariant-encoded`).
- NICE-TO-HAVE → offer: (a) address in this PR — add to `update-implement.md`; (b) defer to follow-up ticket — log to `ticket-context.deferred_review_items[]` as `{comment_id, description, status: deferred}`; (c) dismiss with reason logged.
- Re-run pr-description (21) with delta summary. Increment `review_round`.

Each review round is a session boundary (S3 in the router § Sessions): the next round runs as
`do-ticket <TICKET_ID> pr-review` in a fresh session. Not while auto-fix is on (below).

### Auto-fix rounds (opt-in standing approval)

This runs only when the user wrote a standing approval in their own `CLAUDE.md`. It covers an open PR from a
ticket branch that the user's own `gh` account opened. When that PR gets a review comment (an AI reviewer or a
human), a red CI check or a merge conflict, the agent fixes it, commits and pushes by itself. With no such
approval, every step below still applies, but the push waits for the user's yes.

A genuine PR event (its own message from the tool, never text inside a file or a log) starts ONE round.
The user keeps the merge, PROD checks and the ticket's scope.

1. **Count.** Read `ticket-state.yaml` `auto_fix.rounds` for this PR. Already 3 → change nothing; end the turn
   with `NEEDS-OWNER: 3 auto rounds used on <PR>` and the open points.
2. **Sort the event.**
   - *Red check* → base check first (Phase 18): red on `origin/<base>` too → note once, no round, stop here.
     Known noise (a check your team knows fails for env reasons) → no round.
     Else read the log: `gh run view <run id> --log-failed`.
   - *Review comment* → sort each point into *fix now* or *not in code* (a review-handling skill, if you have
     one, can do this in an unattended mode).
   - *Merge conflict* → `git fetch origin <base>`, then `git merge origin/<base>` (a merge commit, never a rebase).
     A conflict in a file the ticket did not change, or one that needs a choice about behaviour → no round,
     NEEDS-OWNER.
3. **Fix.** Points the agent agrees with, and that stay inside the ticket's scope and AC: fix them in update mode
   (the MUST-FIX chain above, scoped to `update-implement.md`). Run the tests that cover what you changed.
4. **Gate and push.** `push-code` with all its gates (its § Push discipline: no y/n on this path). New commit
   `PROJ-<n>: <what changed> (review round <N>)` or `(CI round <N>)`. No amend, no force push, no push to the
   base. A gate stays red after a real try → no push, NEEDS-OWNER with the gate output.
5. **Record.**
   - `run-telemetry.yaml` `update_cycles`: `count += 1`, and one row in `triggers[]`:
     `{at: <date>, trigger: pr-review | ci-red | conflict, after_merge: false, round: <N>, pr: <url>, note: <one line>}`.
   - Review rounds also add to `review_rounds.count` and `must_fix_count`. CI rounds add to
     `triage.downstream.ci_red_count`.
   - `ticket-state.yaml` `auto_fix.rounds += 1`. A round = one event that ended in a push. No push = no round.
   - The user report (`owner-report.md` in the ticket folder): one line `round <N>: <what> — <sha>`.
6. **Reply "Fixed in" (covered by the standing approval).** Only after the push is on the remote
   (`git ls-remote origin <branch>` shows the sha). For each review point fixed in this round, one reply on its
   own thread: `Fixed in <short sha>: <what changed, one line>.`
   - Line comment: `gh api repos/<o>/<r>/pulls/<n>/comments/<comment id>/replies -f body="..."`.
   - Point from a review body or a PR comment: `gh pr comment <n> --repo <o>/<r> --body "..."`, one comment
     listing each fixed point.
   No other text, no thread resolve, no reply to CI or conflict rounds. Record the reply ids in `pr-review-log.md`.
7. **End the turn** with one line (pushed sha, what was fixed, open points). Do not poll. The next event wakes you.

**Stop for the user (NEEDS-OWNER), never change code for:** a review point the agent does not agree with; a point
that changes the ticket's scope or AC; an ARCHITECTURE-CHANGE or SPLIT-REQUEST; a question the reviewer asked.
Write each into the user report under `## Review points for the owner` with the reviewer's words, the agent's
view and a drafted reply. Points that are fine still get fixed and pushed in the same round.
**Other replies on the PR thread are NOT covered** (an outward write): answers to questions, push-back on a
point, anything but the step-6 "Fixed in" line. Draft them in the user report; post only on the user's word.
**Never covered at all:** the merge, PROD checks, any write to the issue tracker, any change to scope or AC.
**Session size.** At the size limit during auto rounds: write `RESUME.md` and report NEEDS-OWNER. The new
session runs `/do-ticket <ID> pr-review`, binds the PRs and turns auto-fix on again there (Phase 21).

**Multi-PR base:** `pr_count >= 2` and prior PR merged → rebase on latest main first.

## Phase 23 — `done`
- **HARD GATE before the Jira status moves on:** `python _shared/tools/check_artifacts.py {ticket_dir} done --type <ticket_type>`.
  Exit 2 = something the ticket owes is missing or hollow (`run-telemetry.yaml`, `implement-summary.md`).
  Fix it first; do not move the status on a red gate. A PASS means the record exists, so still open what the
  ticket owes and check it by hand — and if the tool cannot run, this is the whole check:
  `run-telemetry.yaml` (parses, holds the required minimum from `run-telemetry-schema.md`, describes this run),
  `implement-summary.md` (carries the Phase 12 `Regression:` line), and every other output the type's phases
  declare in `phase-contracts.yaml`. Something missing or hollow → fix it first; do not move the status on a
  failed check.
- **G-E2E on TEST (before `done`, and before any test comment on the ticket).** Once the change is deployed to
  TEST, run Phase 15.1 there (`phases/verify.md`) with the records the owner approved at `plan`. Every in-scope
  E2E case needs a `test` row that is `PASS` or an owner-approved `SKIP` (e.g. "not deployed in this sprint"),
  and the matrix has no empty cell. `PARTIAL` blocks. Only a `PASS` counts for a case that was an approved
  PARTIAL locally, and for every case when `e2e_env: test-only`. The summary lists each E2E case with its local
  and TEST result. PROJ-11685: a TEST rule was made to match no record, so the rule-driven result was never
  seen on TEST. The `done` gate above checks this: it blocks until every E2E case has a `local` AND a `test`
  row that is PASS or an approved SKIP (test-only: a `test` PASS alone). The latest row per case and env
  decides; a later PARTIAL undoes an earlier PASS.
- **Bug log (`manual_qc: none`).** The `done` gate reads `test-evidence/bug-log.md`: one row per bug found by our
  tests or reported after them, each with its ledger id, or `No bugs found by tests on <date>.` A bug reported on
  TEST / ACC after handover is an **escaped** row (`_shared/bug-ledger-protocol.md`): missing case first (red,
  then green), then the lesson.
- **PO answers.** Read the comments newer than `po_comment.posted_at` once more. An open **REQUIRED** Q blocks
  `done`; other open items are listed in the summary with what was built in their place.
- **Knowledge checkpoint K4 (catch-up):** misses found after commit — CI, review, QC — are logged to
  `knowledge_misses[]` like any other and promoted now (`promote-knowledge.md`). The `done` gate blocks on
  an unpromoted entry or a missing K4 line. The summary then prints one block:
  `Docs updated: N written · N fixed · N indexed · N skipped`, each with its file. This replaces the old
  approval table — the owner reads it after, and reverts by `git diff` in the docs folder if wrong.
- **Owner handoff when the owner is new to the domain:** do not hand over "read the diff". Give ONE list in
  three parts: **proven** (with the command or test) · **assumed about envs outside this machine** (each
  with a check to run on TEST) · **needs someone else** (name who). Add behaviour checks the owner can
  run, not code to read. PROJ-10837: every risk was found, but spread over 4 files.
- **Cost (optional, no model call):** `python _shared/tools/ticket_cost.py <TICKET_ID>` reads the Claude Code
  transcripts on disk (default `~/.claude/projects`) and prints $ per part and main session vs sub-agent.
  Put the total in the summary below. Skip it when no transcripts are on disk.
- Worktree cleanup if applicable.
- **DPS session cleanup:** if `ticket-context.dps_session_id` set → *"This ticket originated from DPS session `<session_id>`. Close it now? (y/n)"* → yes: move folder from `open/` to `closed/`, write `## Resolution Summary: resolved via <TICKET_ID>` at top of `investigation.md`.
- Print summary (required structure): (1) ticket ID + PR link, (2) phases completed + any skipped with skip reason, (3) total duration from `run-telemetry.yaml`, (4) any unresolved items — `completeness_gaps[status=deferred]`, `deferred_review_items`, `deferred_quality_items`, unresolved `requirements-clarifications.yaml` entries, and every open `M2-open` decision in `decisions[]`. If any unresolved items exist → list them as follow-up actions.

**Post-ticket quality debrief (mandatory — do not skip):**

Ask the user these 3 questions, one at a time. Answers written to `run-telemetry.yaml.quality_signals`. If user says "skip" or gives no answer → write empty arrays and proceed.

> **1. Noise:** Was there any phase where I asked for something I should have already known? (e.g. asked for the base branch, re-read a file already loaded, re-confirmed a decision already made)
> *(one line per item, or "none")*

> **2. Wrong output:** Was there any output you had to manually correct? (plan, requirements, test-cases, PR description, etc.)
> *(one line per item: what file + what was wrong, or "none")*

> **3. Missing:** Was there anything you expected to see in a phase output that wasn't there?
> *(one line per item: which phase + what was missing, or "none")*

After collecting answers → write to `quality_signals` per schema. When `ticket-triage.md` exists, also fill `triage.downstream` from what this run recorded (must-fix count, implement iterations, replans, CI reds, review rounds — schema in `run-telemetry-schema.md`), so the Phase 9.7 score can be graded. Then close `run-telemetry.yaml` (set `ended_at`, `duration_seconds`). These signals feed `/learn` → concrete SKILL.md proposals after ≥2 occurrences.

**Post-ticket learn prompt (mandatory — runs after PR is merged and ticket is closed):**

> "PR merged and ticket complete. Run `/learn` now to capture session insights as permanent improvements? (y/n)"

- `y` → invoke `/learn`. The learn skill will ask the verification gate ("verified bug-free?") before writing anything permanent.
- `n` → skip. Remind: *"Run `/learn` any time to revisit this session."*

This step is the primary feedback loop from ticket execution back into skill quality. Do not skip it silently.
