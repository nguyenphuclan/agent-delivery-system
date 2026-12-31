---
name: scan-init
description: >
  Scan a project and produce structured artifact groups consumed by do-ticket and other skills. Supports sub-commands per artifact group. Outputs to public-project-docs/<project>/. Stale-checks before each scan; calls live-sync after each write.
  Use for a repo that is new to you: "I just joined this project", "onboard me", "what breaks here" (git-history.md).
  Also owns `scan-update <artifact>` - refresh one artifact group that was scanned before (the same scan with --force).
---

# SKILL: scan-init
Version: 2.1.0
Description: >
  Scan a project and produce structured artifact groups consumed by do-ticket and other skills.
  Supports sub-commands per artifact group. Outputs to public-project-docs/<project>/.
  Stale-checks before each scan; calls live-sync after each write.

**Global content rule — read before writing any artifact:**
Follow `_shared/doc-durability-protocol.md`. Scans are the largest producer of doc surface in the
system, so they are the largest producer of rot. Record features, ownership and repo boundaries
plus durable named surfaces (tables, queues, routes, procs); do **not** record literal values,
class names, file paths or line numbers in living artifacts. The three exception artifacts where
a location IS the payload — `_concerns.yaml`, `incidents.yaml`, `_maturity.yaml` — plus the
operational handles in `build/*.yaml` and the pattern literals in `conventions/security.yaml`,
are named in the protocol and are unaffected by this rule.

**Companion specs (authoritative — do NOT inline here):**
- `surface-layers.md` — 8 mandatory navigation surfaces (S1-S8) + 4 content-coverage rules (C1-C4) every scan emits. Required for agents to answer general questions without re-reading code. Verified by `scan-init verify`. Highlights: S1 features_summary; S2 overloaded_terms registry; S3 subtypes per entity; S4 see_also cross-links; S5 side-by-side comparison artifacts for ≥2-variant concerns; S6 acronyms.yaml glossary; S7 `consumer_resolved:` on topology orphan flags; **S8 lifecycle_traces/<entity>.yaml promoted from DPS findings**; C1 gateway_contract; C2 background_workers per service; C3 feature_flags_catalog; C4 failure-mode template. Empirically derived from (a) the 34-case scan-quality test (28 pass / 6 partial → S1-S7 + C1-C4) and (b) the PROJ-2016 do-ticket-analyze test (80% impact coverage; 3 code-lifecycle traps missed → S8).

---

## Sub-commands

Open only the file of the command you run. `scan-init all`: open each file when its turn comes.

| Command | Produces | Tier | File |
|---|---|---|---|
| `scan-init code` | `code/domain_index.yaml` + shards | 1 (auto) | `commands/code.md` |
| `scan-init db` | `db/db_index.yaml` | 1 (auto) | `commands/db.md` |
| `scan-init domain` | `domain/_index.yaml`, `domain/<Entity>.yaml`, `domain/_glossary.yaml`, `domain/_maturity.yaml` | 2 (scaffold + user confirm) | `commands/domain.md` |
| `scan-init build` | `build/build.yaml`, `build/run.yaml`, `build/test.yaml` | 1 (auto) | `commands/build.md` |
| `scan-init conventions` | `conventions/git.yaml`, `conventions/ci.yaml`, `conventions/security.yaml` | 1 (auto) | `commands/conventions.md` |
| `scan-init incidents` | `incidents/incidents.yaml`, `incidents/_concerns.yaml` | 1 (auto) — Jira-sourced | `commands/incidents.md` |
| `scan-init topology` | `topology/topology.yaml`, `topology/_concerns.yaml` | 1 (auto) — cross-repo + optional infra | `commands/topology.md` |
| `scan-init flows` | `flows/business_flows.yaml`, `flows/_concerns.yaml` (+ the `business_flows_ref:` line in `flows/flow_index.yaml`) | 2 (scaffold + user confirm) — business flows (reassignment, flagging, sync, etc.) with triggers × effects × known_gates. Consumed by do-ticket Phase 6c flow-gate and DPS flow-trace. `_index.yaml` key: `business_flows`. | `commands/flows.md` |
| `scan-init all` | Runs all sub-commands in order above | — | this file |
| `scan-update <artifact>` | Refreshes one group: `scan-init <artifact> --force`, for every artifact above | same as the artifact | this file |
| `scan-update --schema-bump` | Bumps `schema_version`, then re-scans everything | — | this file |
| `scan-init verify` | Coverage + schema validation across all artifact groups | 1 (auto) | `commands/verify.md` |
| `scan-init verify --establish-baseline` | After verify passes 100% → write `baseline:` block to `_index.yaml` | 1 (auto, gated by verify pass) | `commands/verify.md` |
| `scan-drift check` | Detect source/skill/schema drift since baseline → append entries to `drift_since_baseline` | 1 (auto) | `commands/verify.md` |
| `scan-drift resolve <drift-id>` | Run the `proposed_action` for a drift entry → mark `status: processed` | 1 (user invokes per entry) | `commands/verify.md` |
| `scan-drift refresh-baseline` | After all drift entries are `processed`/`dismissed` → bump `baseline.established_at` to now | 1 (user-confirmed) | `commands/verify.md` |

**Write-back artifacts (not produced by scan-init — written by other skills):**
- `patterns/_index.yaml` — bootstrapped by `do-ticket` plan phase auto-induction on first run; accumulates ticket-by-ticket. scan-init only tracks its status in `_index.yaml`.
- `scan-api-docs/gateway_api_docs.yaml` — produced by `scan-api-docs`. scan-init only tracks its status.

`scan-init all` is the first-time onboarding command. Individual sub-commands refresh one artifact group.

---

## Common — Startup & Per-sub-command Pattern

### Resolve output path

```
1. Read active project name from _config/projects.yaml → active
2. Output root: public-project-docs/<project>/
3. Create subfolders if missing: code/ db/ domain/ build/ conventions/ incidents/ topology/ flows/
4. Read public-project-docs/<project>/_index.yaml (master registry)
```

### Per-sub-command execution pattern

Invoke with `--force` to skip the stale check and run unconditionally (this is what `scan-update` does).

**`max_defer_days` per artifact group** (used in stale check step 1):

| Sub-command | max_defer_days | Reason |
|---|---|---|
| code | 7 | Code changes frequently |
| db | 3 | Migrations happen regularly |
| domain | 30 | Domain docs are stable |
| build | 14 | Build config rarely changes |
| conventions | 30 | Conventions very stable |
| incidents | 14 | Bugs are resolved on weekly cadence; daily refresh is overkill |
| topology | 10 | Infra changes slowly, code changes weekly — compromise. Cross-links incidents on every refresh. |
| flows (`business_flows`) | 30 | Business flows are very stable (reassignment, flagging, sync don't change shape often). Re-scan when a major new feature lands or a flow gains a new trigger channel. |

For every sub-command (except `all`):

```
1. STALE CHECK  (skipped when --force)
   Read _index.yaml → artifacts.<sub-cmd>.fingerprint + last_updated
   Compute source fingerprint (see per-sub-cmd section for source_globs)
   If fingerprint matches AND last_updated < max_defer_days → emit "FRESH, skip" and exit

2. EXTRACT
   Run sub-command-specific scan (see below). Before you write "no consumer" or "no publisher": § What the Agent Must Never Do

3. WRITE ARTIFACT(S)
   Write artifact file(s) to output subfolder
   Increment: never buffer all output, write each file as it completes

4. LIVE-SYNC (optional)
   Call: doc-manager live-sync <artifact_path> edit
   (or `create` if new file)
   `doc-manager` is not part of this repo. It stands for whatever keeps your docs index in
   step with new files. If you have none, skip every `doc-manager live-sync` line in this file.

5. UPDATE _index.yaml
   Update artifacts.<sub-cmd>: path, last_updated, fingerprint, status: fresh
   Recompute phase_readiness for all phases that consume this artifact group
```

### scan_state.json location

Each sub-command has its own state file:

| Sub-command | State file |
|---|---|
| code | `code/scan_state.json` |
| db | `db/db_scan_state.json` |
| domain | `domain/domain_scan_state.json` |
| build | `build/build_scan_state.json` |
| conventions | `conventions/conventions_scan_state.json` |
| incidents | `incidents/incidents_scan_state.json` |
| topology | `topology/topology_scan_state.json` |
| flows | `flows/flow_scan_state.json` |

Resume rule: if state file exists with `status: in_progress` → resume from `last_position`. If `status: done` → skip (already fresh, confirmed by stale check).

### Two honesty rules for every sub-command (2026-08-29)

- **Say which repos you searched.** On one project the configured scope was 9 repos while 32 were on
  disk. Four wrong topology flags came from consumers in repos outside the scope. "Not found in all
  repos" must mean the repos on disk, or the claim must name the subset.
- **Count before you write a count.** Header totals were copied by hand from the last run and drifted:
  incidents said 93 for 92 entries, db said 123 for 124, topology used one id twice. Count the file;
  never copy the old header's number.

### Fingerprint definition

```
fingerprint = "sha256:" + sha256( "\n".join(sorted(
    "<repo>/<relpath>|<git blob sha>"
    for every file in the group's source_globs
    at origin/<default-branch> of each in-scope repo
)) )
```

**Use git blob shas, not mtime.** The earlier definition was `relpath + mtime + size`. `mtime`
changes on every clone, checkout and pull even when the content is byte-identical, so that
fingerprint reports DRIFT constantly and means nothing. That is how placeholders survive: a value
that is always wrong gets replaced by a value that is never checked. A blob sha is the content
hash the VCS already computed, is stable across clones, and listing a whole repo takes ~0.1s.

**Read the default branch, not `HEAD`.** Repos sit on feature branches routinely. A baseline
describes the default branch; a fingerprint taken from a branch HEAD describes one person's work
in progress.

**Record the default-branch commit per repo next to the fingerprint.** The hash says *whether*
something changed; the commit says *what*, and is what a human can diff.

#### Honest values when the artifact is not fully reconciled

| value | when |
|---|---|
| `sha256:<64-hex>` | the artifact was verified against the source it covers, this run |
| `fingerprint_pending` | the artifact was refreshed only PARTIALLY (e.g. added files read, modified files not). MUST carry `fingerprint_pending_reason` |
| omitted | the artifact has no source_globs (hand-curated). Say so in a `fingerprint_not_applicable` note |

Stamping a real hash on a partially-reconciled artifact is the failure this table exists to
prevent: it converts "not checked" into "verified" in one silent step, and every later run
inherits the lie.

---

## scan-update

`scan-update <artifact>` = `scan-init <artifact> --force`, for **every** sub-command in the table above. Other
skills and protocols call it by this name.

**Before it runs:** `public-project-docs/<project>/_index.yaml` must exist. Not found → stop: "No scan on record
for this project. Run `scan-init all` first."

Then the normal execution runs: extract → write → live-sync → update `_index.yaml`. Only the stale check is skipped.

- Tier 2 groups (`domain`, `flows`) scaffold and then wait for the user. Never report them refreshed on the
  strength of the scaffold alone.
- Follow `_shared/doc-durability-protocol.md`: when a re-scan finds a literal value, class name,
  file path or line number in a living artifact, **delete it and leave the repo + durable-surface pointer**. Do
  not update it to the new value. Updating resets the clock on the same rot; removing ends it.

### scan-update --schema-bump

Use it when the artifact structure changed, so every artifact must match the new schema.

1. Read the current `schema_version` from `_index.yaml`.
2. Bump it to the new version (from this file's header) and write `_index.yaml`.
3. Call live-sync: `doc-manager live-sync _index.yaml edit`. Never skip it.
4. Run `scan-init all --force`.

---

## scan-init all

Runs all sub-commands sequentially. Intended for first-time project onboarding.

**Resume support:** before running, read `all_scan_state.json` (sibling of `_index.yaml`):
- If exists with `status: in_progress` → skip sub-commands already in `completed[]`, resume from `next_pending`
- Write `all_scan_state.json` after each sub-command completes (not at end)

```json
{
  "status": "in_progress",
  "started_at": "<ISO>",
  "completed": ["code", "db"],
  "next_pending": "domain",
  "failed": []
}
```

```
Order: code → db → domain → build → conventions → incidents → topology → flows
flows is tier 2: stop for the user's confirmation of each flow.

For each sub-command:
  1. Run stale check
  2. If FRESH → skip with "already fresh" message
  3. If STALE/MISSING → run sub-command
  4. If sub-command FAILS → log to all_scan_state.failed[], emit warning, continue
     Special case: if code FAILED → before running domain, warn: "code scan failed — domain entity detection may be incomplete. Proceed? (y/n)"
  5. Update all_scan_state.json (mark completed or failed)
  6. Print summary table at end
  7. Repo new to the user: open git-history.md and run it.
```

**Summary table format:**
```
scan-init all — complete
  code:         fresh (skipped)
  db:           ✓ 47 tables, 12 enums, 3 views
  domain:       ✓ 8 entities scaffolded, 3 skipped by user
  build:        ✓ 4 repos, 6 services, 3 test projects
  conventions:  ✓ git + ci + security written
  incidents:    ✓ 137 tier-1 incidents extracted (12 skipped thin, 4 keyword patterns flagged)
  topology:     ✓ 23 queues mapped (infra_coverage: full, 5 high-severity health_flags, 8 incident cross-links)
  flows:        ✓ 14 flows written, 2 skipped by user
_index.yaml updated. phase_readiness recomputed.
```

---

## Master _index.yaml — Update Protocol

After each sub-command completes, update `public-project-docs/<project>/_index.yaml`:

```yaml
artifacts:
  code:
    path: code/domain_index.yaml
    last_updated: <ISO>
    status: fresh
    fingerprint: <sha-of-source-aggregate>
    required_by: [6, 9, 10]      # phase_readiness gates only on required_by
    optional_for: [11]            # useful context but does not block the phase
  db:
    path: db/db_index.yaml
    last_updated: <ISO>
    status: fresh
    fingerprint: <sha256, see Fingerprint definition>
    required_by: []               # no phase hard-requires the DB artifact
    optional_for: [6, 9]          # useful for analyze + plan but not blocking
  domain:
    path: domain/_index.yaml
    last_updated: <ISO>
    status: fresh | stale | missing
    fingerprint: <sha>
    required_by: [7, 19]
    optional_for: [9]
  build:
    path: build/build.yaml
    last_updated: <ISO>
    status: fresh
    fingerprint: <sha>
    required_by: [9, 10, 14]
    optional_for: [12]
  conventions:
    path: conventions/git.yaml
    last_updated: <ISO>
    status: fresh
    fingerprint: <sha>
    required_by: [17, 18, 21]
    optional_for: []
  patterns:
    path: patterns/_index.yaml
    last_updated: <ISO>
    status: fresh | stale | missing
    fingerprint: <sha>
    required_by: []               # optional everywhere — auto-induction is the fallback
    optional_for: [9]
  incidents:
    path: incidents/incidents.yaml
    last_updated: <ISO>
    status: fresh | stale | missing
    fingerprint: <sha>
    tier1_count: <n>
    tier2_count: <n>              # 0 until tier 2 implementation lands
    jira_project: <KEY>
    required_by: []               # never blocks — agent should read if present
    optional_for: [5, 6, 7, 9]    # analyze + plan + implement benefit
  topology:
    path: topology/topology.yaml
    last_updated: <ISO>
    status: fresh | stale | missing
    fingerprint: <sha>
    queue_count: <n>
    high_severity_flags: <n>      # surfaced in scan freshness check
    infra_coverage: full | partial | none
    required_by: []               # never blocks
    optional_for: [5, 6, 7, 9]    # higher leverage than incidents for messaging tickets
  api:
    path: scan-api-docs/gateway_api_docs.yaml
    last_updated: <ISO>
    status: fresh | stale | missing
    fingerprint: <sha>
    required_by: []
    optional_for: [15]            # produced by scan-api-docs, not scan-init

phase_readiness:
  6:  { ready: true,  missing: [] }
  7:  { ready: false, missing: ["domain/_index.yaml — not yet scanned"] }
  9:  { ready: true,  missing: [] }
  10: { ready: true,  missing: [] }
  12: { ready: true,  missing: [] }
  14: { ready: true,  missing: [] }
  17: { ready: true,  missing: [] }
  18: { ready: true,  missing: [] }
  19: { ready: false, missing: ["domain/_index.yaml — not yet scanned"] }
  21: { ready: true,  missing: [] }
```

`phase_readiness[N].ready = true` when **all artifacts with N in `required_by`** are `status: fresh`.
Artifacts in `optional_for` do NOT affect readiness — they are loaded if fresh, silently skipped if missing/stale.

---

## scan-gap-signals.yaml — downstream feedback

**Location:** `{project_docs}/scan-gap-signals.yaml`

Written by downstream skills (do-ticket, DPS) when a scan artifact proves insufficient at runtime. Read by `/learn` and `scan-update` to propose targeted re-scans.

```yaml
# scan-gap-signals.yaml — accumulated signals from downstream skill failures
# Written by: do-ticket (FM-FINGERPRINT-STALE), DPS (DPS-FM-NO-DOMAIN-MATCH, DPS-FM-CROSS-PROJECT-MISSING-INDEX)
# Read by: /learn, scan-update

signals:
  - id: sg-001
    source_skill: domain-problem-solver
    source_session: terminate-603-bug-2026-05-02
    fired_at: 2026-05-02T11:00:00
    artifact: code/domain_index.yaml
    sub_command: code
    gap_type: missing_entity     # missing_entity | stale_artifact | wrong_layer | missing_index
    detail: "ServiceOrder.OnHoldReason not found in any shard"
    entity: ServiceOrder.OnHoldReason   # set for missing_entity only
    proposed_action: "scan-update code"
    status: open                 # open | addressed | dismissed
```

**`gap_type` values:**
- `missing_entity` — entity referenced in problem/analysis not in domain index
- `stale_artifact` — fingerprint mismatch at phase gate
- `wrong_layer` — shard assignment was wrong (entity found in wrong domain)
- `missing_index` — entire artifact group not yet scanned

**append-only:** each signal is a new entry. Never overwrite existing entries — mark `status: addressed` when re-scan covers the gap.

**`/learn` consumption:** group by `sub_command + gap_type`. If same sub_command has ≥3 `open` signals → propose `scan-init <sub_command> --force`. If same `entity` appears in ≥2 missing_entity signals → propose adding it to domain index manually via `scan-update domain`.

---

## What the Agent Must Never Do

- Conclude "no consumer" or "no publisher" from a SOURCE-ONLY scan. Two shapes are invisible to it and
  both produced false high-severity flags: (1) a consumer deriving from `BackgroundService` instead of
  the shared `Subscriber` base — this is what made one finding claim a queue had gone unconsumed for
  three months; (2) a publisher that is a scheduler table row in the DATABASE with no class anywhere.
  Before raising "nothing reads this", check the DB-driven and base-class-divergent paths.

- Skip Phase 1 even if the project looks simple
- Assign a layer to any domain before Phase 1 is complete
- Force-fit an unclear complexity pattern — use `UNKNOWN`
- Read entire file contents when only class/function names are needed
- Delete any domain block without asking the user
- Skip writing state file after each directory (`code` sub-command)
- Re-scan a directory already in `scanned_dirs` (except on version mismatch)
- Write to `D:/agent-index/` — output is always `public-project-docs/<project>/`
- Prompt user for every op in `build` or `conventions` — these are fully automatic
- Write `domain` entity files without user confirmation per entity (Tier 2)
- Write or modify the `baseline:` block from any sub-command other than `scan-init verify --establish-baseline` or `scan-drift refresh-baseline`
- Delete entries from `drift_since_baseline` — append-only. Change `status` to `processed`/`dismissed` instead. Archival happens only in `scan-drift refresh-baseline` step F-4.
- Use placeholder strings as fingerprints. See **Fingerprint definition** above for how a real one is computed. If an artifact was only PARTIALLY reconciled, write `fingerprint_pending` with a `fingerprint_pending_reason` — never a placeholder that looks like a hash, and never a real hash you did not earn.
