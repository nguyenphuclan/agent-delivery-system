# do-ticket — design part

Phase procedure for phases 7 `invariant-scope`, 8 `test-cases`, 8.7 `blast-radius`, 9 `plan`, 9.5 `fe-impact-check`, 9.7 `triage`, 9.8 `legacy-contract`. The router is `../SKILL.md`: trigger, state files, the phase list, the
generic phase loop, gates and rules. Inputs and outputs of each phase are in `../phase-contracts.yaml`.
A bare file name here (`blast-radius.md`, `triage-scoring.md`, …) is a do-ticket companion file in
`~/.claude/skills/do-ticket/`.

## Phase 7 — `invariant-scope`
Skipped when `ticket_type ∈ {doc-only, hotfix, refactor}` or no entity has a domain shard.

## Phase 8 — `test-cases`
Show count + offer edit → user picks proceed/edit. **Error-path coverage check:** every `must not / cannot / reject when` constraint in analysis must have ≥1 negative test case → otherwise G1.

**Full-flow check (G-MATRIX) — the phase is not done until all three hold** (the owner did not want to miss
cases, above all the full-flow ones):
- `test-cases.md` has a `## Variant matrix` with 0 empty cells, and a row for every type named in
  `requirements.md` / `requirements-enriched.md` / `requirements-analysis.md` (grep the type words; do not
  trust the matrix's own list).
- It has an `## E2E track` with an `[E2E]` case for every in-scope row's `E2E full flow` cell.
- No E2E case enters through a shortcut (recalc, API seed instead of GUI, existing record).
A failure goes back to `write-test-cases`; it is a defect, not an owner question. An out-of-scope cell needs
a decider: `[AI-decided — <reason>]` is allowed in AI-first and is listed in the S1 print for the owner.

**Test as if there is no QC (`manual_qc: none`) — read `../no-manual-qc.md` now.** `test-cases.md` gets a
`## Case sources` table answering `CS-1` … `CS-12` (`covered → TC-…` or `n/a — <reason>`). `CS-3` needs the caller
list, so it is filled at the end of 8.7. A strategy that shrinks the list is not allowed. A missing source is a
defect: back to the test-case step, not an owner question.

**The shape `check_artifacts.py` reads** (whatever writes `test-cases.md` must produce it):
- Each case is a heading `## TC-01 — <title>` or `## E2E-01 — <title>`. An E2E case carries the `[E2E]` tag.
  A case dropped later stays as `## TC-18 — removed in v2`.
- `## Variant matrix` holds one table. First column = the type (one row per type). One column header names
  `E2E` (e.g. `E2E full flow`); the other columns are the variants (e.g. `date set`, `date empty`, `old data`).
- Every cell is one of: case id(s) that have a heading in the file · `n/a: <reason>` (never in the E2E
  column) · `out of scope: <reason> — <who decided>`. Empty, `TBD` or `<placeholder>` blocks.
- `## E2E track` holds the E2E cases, each with its entry points in order and a `Test data on TEST` line.

## Phase 8.7 — `blast-radius`

Counts the legacy surfaces the change touches, inventories the extension points that already exist, and
**arms the gates**. Counting only — **no design**. Full spec, commands and artifact shape in
`blast-radius.md`.

**Why it exists:** on PROJ-11332 four design shapes died one after another, each on a fact a grep produces
in seconds (a status field assigned in 183 places · an updater that turned out to be an upsert · a flow
that did not exist). The design ran before the read.

**Step 0 is a cheap probe:** if nothing shared is touched, write 5 lines with `armed_gates: none` and stop.
That is the intended path for most tickets — do not manufacture surfaces to look thorough.

**Output:** `{ticket_dir}/blast-radius.md` + `ticket-context.blast_radius.*` + `ticket-context.armed_gates[]`.

**Gate:** `plan` (9) may not be written until this artifact exists. Any count in `plan.md` absent from
`blast-radius.md` is a defect. *"Rather than adding infrastructure"* is not a valid reason until the
extension-point inventory is on disk **and empty**.

**End of 8.7 with `manual_qc: none`:** fill `CS-3` in `test-cases.md` (one "still works" case per caller), then
run **blind tester pass 1** (`../no-manual-qc.md` § B): a fresh subagent that never sees `test-cases.md` writes its
own case list from the ticket, the analysis and the caller list. Add every real case it has and we lack; record it
in `test-evidence/blind-cases.md` `## Pass 1`.

**Skip:** `doc-only`, `spike`. **Lite** (touched-method counts only, no inventory): `hotfix`.

## Phase 9 — `plan`
- Save `plan_written_at: <now>`.
- **Read `blast-radius.md` first.** Every count in the plan must come from it; never re-derive or estimate.
  With `armed_gates: none`, plan at normal depth and skip the legacy-contract machinery entirely.
- **DPS handoff mode:** pre-set `strategies_picked.implement = <dps_suggested_strategy>` before strategy selection runs (treat as user-provided override). Surface any `dps_open_assumptions` not yet acknowledged as G1 items here.
- Pattern injection: load `do-ticket-patterns.md` → match registry → if match found: inject as decision card. If no match → run **auto-induction** (sample 3-5 sibling files) per `do-ticket-patterns.md` "Auto-induction" section → inject + **write-back**: append discovered pattern to `{project_docs}/patterns/_index.yaml` (create file if missing) + update `_index.yaml` artifacts.patterns. This is how `patterns/_index.yaml` is bootstrapped — it does not exist until first plan run, and grows ticket-by-ticket.
- Every non-trivial decision logged per `_shared/decision-confidence-protocol.md` with confidence tag (high/medium/low) + evidence cards.
- **Every decision also carries `mode`** (router § Decision modes) → write `ticket-context.decisions[]` per
  `ticket-context-schema.md`: `M1` (+ the command that settled it) · `M2-open` (+ `options_count`) ·
  `M2-absolute` (+ `source`, `revisit_when`) · `M3` (+ `rounds` that carried a **new code fact**). The mode
  is a router, not a label — it records what was owed. Checked at Phase 9 exit and again at G-T0.
- **Structural-quality gate (per `code-quality-review.md` §A):** fold a `structural_quality` decision group into the plan — answer the 5 plan-time-knowable questions (layer placement · new-vs-extend-fat-method · improve-vs-mirror (do not copy a weak nearby pattern just because it exists) · duplication-of-existing-logic · base-value-impact via `_field_impact.yaml` lookup). Record under a `## Structural quality` heading in `plan.md` + `ticket-context.structural_quality_decisions[]`. These ride the confidence-gated review below — a flagged/`low`-confidence answer surfaces in the ≤5 CRITICAL items; all-clean auto-proceeds with no extra prompt. Skipped for `doc-only`, `spike`, `hotfix`; `migration-only` runs the layer-placement + base-value-impact questions.
- Lite mode for `bugfix-small` and `hotfix`: ≤1-page plan.
- **E2E env — decide once, now: `e2e_env: local+test | test-only`.** Write it in `plan.md` § `E2E env`
  with the reason and the table below, and in `ticket-context.e2e_env`. `local+test` is the default. Propose
  `test-only` only when **all six** rows are `yes — <evidence>`; one `no` → `local+test`. Cross-service,
  queue, FE+BE, migration and config tickets always stay `local+test`.

  | Key | `yes` when | Evidence to name |
  |---|---|---|
  | `no_new_cross_service_hop` | the diff adds no new call, queue message or event between services (old ones may run) | the caller list in `blast-radius.md` |
  | `no_fe_change` | no front-end or mobile file changes | the diff file list |
  | `no_migration` | no DB migration, SQL script or backfill | the diff file list |
  | `no_config_change` | no app settings, permission, reason code, routing or feature-flag change | the diff file list |
  | `real_db_it_red_first` | integration tests on a real DB cover every changed path, were red before the fix, and catch each mutant (`no-manual-qc.md`) | test class + red run + mutant lines |
  | `local_gui_blocked` | the local env cannot run the GUI path anyway (missing permission, shared config, a system that exists only on TEST) | the refusal on disk (status code, message) |

  `test-only` drops **only** the local E2E run. Track B (every TC, API/DB on local), the blind passes, the
  mutants and G-TC stay. The price: a bug the E2E finds on TEST costs a new PR in the same ticket. So the six
  rows keep `test-only` to changes where the local E2E adds little over the real-DB tests. Ask it in the same
  permission question as the TEST writes below (one question, two answers). Record
  `ticket-context.e2e_env: {value, reason, criteria: {<six keys>: "yes — …"}, asked_at, approved_by,
  approved_at, quote}`. Not answered, or answered no → `local+test` applies, and G-E2E wants local rows.
  An unattended run cannot get the yes: it uses `local+test`.
  **Why:** PROJ-11687 and PROJ-11688 pushed past a red G-E2E because a leg exists only on TEST. PROJ-11948
  was a 1-file reorder with 31 real-DB integration runs and 3 caught mutants, and no local user held the
  needed permission, so the local GUI E2E could not run at all.
- **E2E test data on TEST — ask for the write approval once, now.** Collect the `Test data on TEST` lines of
  every E2E case into `plan.md` § `E2E test data on TEST`: each exact record (rule name + match, record type +
  owner, …), why it touches no real data, how it is removed. Ask the owner ONE permission question:
  *"Approve these N writes on TEST for the E2E run?"* — plus, when the plan proposes `test-only`:
  *"And run the E2E on TEST only (no local E2E), because <reason>?"* Record it in `ticket-context.test_env_writes:
  {asked_at, records[], answer, answered_at}`. It does not block the build (AI-first). Not answered yet → it
  goes in the S1 print under "Waiting for the owner". Answered no → each TEST E2E case becomes a skip that
  needs the owner's approved reason at G-E2E, and the owner is told now, not at the end.
  **Why now:** PROJ-11685 asked at the end, got "no other writes", and the TEST full flow became impossible.

**Confidence-gated review (Q6):**
After plan.md written, compute summary:
- avg_confidence = average of all decision confidences
- low_count = count of decisions with confidence=low
- critical_mappings = count from `mapping-integrity-protocol.md` Tier 4/5 if relevant

Decision tree:

| Condition | Action |
|-----------|--------|
| **Any armed gate from Phase 8.7** — `>20` write sites · `>1` write path · any upsert on a creation path · a field whose meaning moves · `no_marker: true` | **Auto-proceed DISABLED.** Show the options table. A self-scored confidence on an unchallenged single design is exactly the number that cannot be trusted here — *loose threshold = blind threshold* |
| `avg_confidence > 0.85` AND `low_count == 0` AND `critical_mappings == 0` AND no flagged risks AND `armed_gates: none` | **Auto-proceed** to next phase. Print 1-line summary: *"Plan written. Confidence: high (12 decisions, 0 low). Proceeding."* |
| Any low-confidence decision OR any CRITICAL mapping OR `risk_profile == critical` OR plan flagged a risk | **G1 surface CRITICAL items only** (per `risk-prioritization-protocol.md`). Show ≤5 items, each with quick-verify action. Do NOT show full plan. User chooses per item: confirm / change / G1-block-and-edit. |
| User passes `do-ticket <ID> plan` (force-restart from plan) | Always show full plan for review (manual override) |

Goal: stop interrupting user when nothing's worth interrupting for. Surface only what matters.

## Phase 9.5 — `fe-impact-check`

Lazy FE compatibility check using the just-written plan as scope. Catches FE-BE contract drift, cardinality mismatches, and missing i18n BEFORE implement — the place mid-implementation surprises usually surface.

**Skip if:** `ticket_type ∈ {fe-only, doc-only, hotfix, refactor, spike}` OR plan touches no public API endpoint OR all affected endpoints are admin/internal (no FE caller).

**Algorithm:**
1. Extract `affected_endpoints[]` + proposed response shape / cardinality / status codes from `plan.md`.
2. Quick FE-consumer probe: grep FE repo for each endpoint URL. None consumed → write `fe-impact-check.md` with verdict `SKIPPED` and continue.
3. Otherwise spawn a narrow Explore sub-agent. Prompt carries the BE plan context (proposed shape, cardinality, status codes) + targeted FE grep scope (only the affected endpoints). Sub-agent reports conflicts (file:line + nature) and a verdict.

**Verdict gate:**

| Verdict | Action |
|---------|--------|
| `SAFE` | Continue to Phase 10. |
| `NEEDS_FE_CHANGE` | G1 surface to user: file follow-up FE ticket OR ack as known gap and continue. |
| `NEEDS_BE_ADJUST` | Loop back to Phase 9 `plan` to reconcile. |

**Output:** `tickets/{ID}/fe-impact-check.md` (small, ticket-scoped — NOT a scan-init artifact).

**Rationale:** Pre-scanning FE module structure is low-ROI for BE engineers. The only FE knowledge a BE engineer actually needs is contract compatibility per touched endpoint — and that is cheapest to derive at plan-time, scoped by the actual BE proposal, with always-fresh greps. Slip files pre-built into scan-init would go stale; an upfront full FE scan would over-collect FE wizard/i18n/state detail that the BE engineer never uses.

## Phase 9.7 — `triage`

Prices the ticket for the **human**: one page saying how much of the user's own review attention this
ticket deserves, and whether the ticket text is lying about that. Full rubric, cap/veto rules and the
output template live in `triage-scoring.md`.

**Output:** `{ticket_dir}/ticket-triage.md` — read by the user, consumed by no skill. Hard cap 60 lines,
service/repo granularity, no file lists, no snippets.

**Algorithm:**
1. Score six axes 1–5 from artifacts already on disk (`plan.md`, `requirements-analysis.md`,
   `ticket-context.yaml`, `fe-impact-check.md`, `{project_docs}/**`): `spread` · `volume` ·
   `difficulty` · `ambiguity` · `risk` · `verifiability`. **No source reads** — the no-inline-code-reads rule
   applies here too; an unsupported score is a *confidence* finding, not a reason to grep.
2. `CLEAR = max(0, 100 − Σ wᵢ·(axisᵢ−1))`, then apply the **lowest** applicable cap. The worst axis sets
   the ceiling — a mean would let one catastrophic axis average into "fine".
3. Evaluate the VETO list → any hit forces mode **RED** (`CLEAR ≤ 20`).
4. Report `confidence` (high/medium/low) **separately**, never folded into `CLEAR`. `low` caps `CLEAR` at
   55, so a shaky estimate can never read GREEN.
5. Trap flag: compare `ctx.triage_prior` (written at Phase 2 from ticket text alone) against `CLEAR`.
   `easy` + `CLEAR < 60` → **⚠ TRAP**, and name the axis responsible.
6. Write `triage` block to `run-telemetry.yaml` (schema in `run-telemetry-schema.md`).

**Then print 3 lines and continue — do not block.** No user gate: this phase asks nothing. It hands the
user a price list; whether they spend less at the gates that follow is their call, not the agent's.

**Skipped for:** `doc-only`, `spike`, `hotfix` (no plan to price; hotfix is critical by definition).
**Confidence capped at `medium`** for `bugfix-small` and `refactor` — a lite plan cannot support `high`.

**The agent's own behaviour is unchanged by the score.** Every gate fires as it would have, with the same
wording and the same evidence. If a future run reads `GREEN` and quietly softens a gate, that is a defect
in the run — the whole value of this file is that the human can trust it without the agent acting on it.

## Phase 9.8 — `legacy-contract` (T0)

**Skipped entirely when `ticket-context.armed_gates` is empty.** Most tickets skip. Full spec, gates and
artifact shape in `legacy-contract.md`.

Assembles **one** file the user approves — `{ticket_dir}/legacy-contract.md` — from `blast-radius.md`
(the counts + the extension-point inventory) and `plan.md` (the shape + options). The user approves a
**predicate**, not a plan, so Phase 12.7 can re-check it by machine.

**This phase RUNS the frozen tests, before any code changes.** Do not edit a repo while its baseline suite
is still running. A baseline is not a promise:

- Print the command, the pass/fail counts, and **the name of every failure**.
- **Record the preconditions.** A baseline captured with Docker down is blind to every DB integration test
  while still printing a comfortable *"147 passed"* — that is what happened on PROJ-11350.
- A baseline whose failures are unnamed hides which capabilities were never exercised at all.

**Gate (G-T0):** print the self-check block, then ask once. Blocking conditions:
`agent_owned_open != 0` · any open choice in the plan with no options · `extension_point: EDIT` while the
inventory has an unexplained "fits: yes" row · frozen baseline missing or its failures unnamed.

**Mode gate** — walk `ticket-context.decisions[]`. Each is a **defect**, not a warning:

| Defect | Meaning |
|---|---|
| `M1` with an open question | it was settleable — settle it, do not ask |
| `M2-open` / `M3` with `options_count < 2` | a bare choice handed to the user |
| `M2-absolute` with no `source` | an outside constraint becomes permanent by accident |
| `M3` with `rounds == 0` | co-solve claimed, never run — **the PROJ-11350 failure exactly** |

**Anti-gaming:** never lower the count by **downgrading a mode**. Relabelling an `M3` as `M2-open` to dodge
the rounds check is the severest defect here — worse than the missing round.

**Phase 11 `implement` may not start** while `armed_gates` is non-empty and `contract_approved_at` is unset.
