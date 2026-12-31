# scan-init: verify and drift

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

| Part | When |
|---|---|
| scan-init verify: steps, result, baseline flag, report | check the artifacts against the source |
| scan-drift check | what changed since the baseline |
| scan-drift resolve | close one drift entry |
| scan-drift refresh-baseline | all entries are closed |

## scan-init verify

Validates that the existing artifacts truly reflect the current source code — coverage check + schema validation + legacy detection. Does NOT modify any artifact; emits a report and updates `phase_readiness`. Optional `--establish-baseline` flag writes the `baseline:` block when verify passes 100%.

**Why this exists:** `artifacts.<x>.last_updated` proves the artifact was rewritten on that date. It does NOT prove every source file is reflected in the artifact. `verify` answers the second question.

**Output**: `public-project-docs/<project>/verify-report.md` (overwritten each run)

### Verify steps

```
V-1  Real fingerprint check (per artifact group)
  For each artifact in [code, db, domain, build, conventions]:
    Glob source files per source_globs
    Compute the fingerprint by "Fingerprint definition" in SKILL.md (git blob shas on the default branch, never mtime)
    Compare with artifacts.<x>.fingerprint in _index.yaml
    If artifact fingerprint is a placeholder string (not sha256:<64-hex>) → flag as "fingerprint never computed"
    If computed != stored → flag as "fingerprint drift"

V-2  Coverage diff (code artifact only)

  V-2.1  Detect shard format per file
    For each code/domain_index_*.yaml:
      If has top-level `entities:` map OR per-entity blocks → format: entity_based
      Else if has top-level `namespaces:` map → format: namespace_based
      Else → format: unknown (warn, skip this shard's coverage contribution)

  V-2.2  Extract "covered identifiers" set per shard
    entity_based shards → covered_entities[] = top-level entity names
    namespace_based shards:
      For each namespace block:
        covered_namespaces.add(namespace path)
        For each path under key_subdirs → covered_subdirs.add(path)
        For each name under key_services → covered_services.add(name)
        For each name under key_enums → covered_enums.add(name)
    Merge across all shards in the repo → covered_set

  V-2.3  Orphan check (each covered identifier exists in source?)
    For each item in covered_set, grep per kind:
      namespace → "namespace <path>" in *.cs (or "@NgModule({" + module name for Angular)
      subdir    → directory exists at the expected relative path
      service   → "class <name>" or "interface <name>" in *.cs (or "@Injectable" + name for Angular)
      enum      → "enum <name>" in *.cs (or "export enum <name>" for TS)
      entity    → "class <name>" in *.cs (or TS class)
    If not found → orphan_identifiers[] (formerly orphan_entities[])

  V-2.4  Uncovered source files
    For each source file under source_globs:
      Determine the file's namespace (.cs: read `namespace ...` line; TS: derive from path)
      If file's namespace IS in covered_namespaces OR file's directory IS under any covered_subdir → covered
      Else → uncovered_files[]
    Exclude generated files (matched per Phase 1.5 "technical" rules) from total count.

  V-2.5  Compute
    coverage_pct = (total_source_files - len(uncovered_files)) / total_source_files

V-3  Legacy layout detector
  Glob public-project-docs/<project>/agent-index/**
  If any file exists → flag as "legacy_layout_present" with file count
  Same check for any folder outside the canonical layout in agent-docs-layout.md

V-4  Schema validator (domain artifact)
  For each file matching domain/<Entity>.yaml:
    SKIP the non-entity files that live in the same folder:
      _index.yaml, _glossary.yaml, _maturity.yaml, _relationships.yaml, _quickref.yaml,
      _concerns.yaml, README.md   (leading underscore)
      acronyms.yaml               (NO underscore — the name is fixed by surface-layers.md S6)
      lifecycle_traces/           (a subdirectory, own schema, per surface-layers.md S8)
    `acronyms.yaml` was reported as an entity file missing every required field the first time
    it existed. surface-layers.md introduced the name; V-4 was never told about it. Any future
    surface-layers file dropped into domain/ needs the same note.
    Required fields: entity, identity, lifecycle
    Optional: state_machine, uniqueness, invariants, related_entities, glossary refs
    Missing required → add to schema_violations[]

  This used to require `entity, source, fields, lifecycle`, which NO domain file had ever
  satisfied, and which the system's own rules forbid:
    * `fields` means a literal column list. `_shared/doc-durability-protocol.md` puts
      "Literal values, FIELD LISTS, line numbers" in the Omit row of its granularity ladder.
      So this check demanded exactly what that protocol bans, and a store that obeyed the
      protocol could never pass verify.
    * `source` meant a source FILE PATH — also an Omit-row item ("a rename silently rots it").
      The durable form of the same fact is the repo plus the named surface, which is what
      `identity` already carries.
  So `identity` REPLACES both. Do not re-add `fields`: a file that lists columns is a file that
  will lie after the next migration.
  Found on a real store: all 5 entity files failed identically on the same two keys — five
  files failing the same way is a schema bug, not five mistakes.
  If domain.status == present_unverified AND no violations → flip status to fresh

V-4b Per-folder _concerns.yaml presence + integrity check
  For each folder in [code, db, domain, build, conventions]:
    If <folder>/_concerns.yaml MISSING → add to concerns_missing_folders[]
    Else load _concerns.yaml:
      Validate schema (folder, last_updated, concerns[])
      For each open concern:
        Check location validity:
          - file:line form → verify file exists and line within bounds
          - table.column form → verify table+column exist in db_index.yaml
        If location stale → add to concerns_stale[] with concern.id
      Count open concerns by business_or_technical → concerns_summary

V-4c Surface-layer checks (see `surface-layers.md` for full spec)
  S1: every business shard has `features_summary:` covering ≥ 80% of `business_modules`
  S2: `code/overloaded_terms.yaml` exists; every detected overload term is registered
  S3: entities meeting subtypes-detection signal have `subtypes:` block (warn only)
  S4: paired-section heuristic — section verb in {create, terminate, cancel, deliver, route, update, link, unlink} has a `See also:` block (warn only)
  S5: ≥ 2-variant signal fires (same field name in ≥ 2 entries within one file, or ≥ 2 documented operations on the same entity with different roles/tokens/flows) but no side-by-side comparison artifact / cross-link found (warn)
  S6: `domain/acronyms.yaml` exists; every short token appearing ≥ 2 times across shards is registered; same short MUST NOT have ≥ 2 distinct expansions across files (partial if it does)
  S7: every `orphan_queue_no_consumer` / `orphan_queue_no_publisher` flag in `topology/topology.yaml` MUST have a `consumer_resolved:` / `publisher_resolved:` OR `consumer_unknown:` / `publisher_unknown:` companion block (fail if missing)
  S8: every critical entity (signal: invariant documented in knowledge_*.md, OR appears in _relationships.yaml propagation, OR has ≥ 1 incident, OR has ≥ 1 RESOLVED DPS session targeting its lifecycle) MUST have a corresponding `domain/lifecycle_traces/<entity>.yaml` (warn if missing); FAIL if a RESOLVED DPS session targeting the entity exists but no lifecycle_trace has been promoted
  C1: gateway shard (api-portal or equivalent) emits `gateway_contract:` block (warn if missing)
  C2: every `code/domain_index_<service>.yaml` with ≥ 1 BackgroundService class has a top-level `background_workers:` section (warn if missing)
  C3: `code/feature_flags_catalog.yaml` exists when ≥ 1 flag matching ^(Enable|Use|Disable|Feature)\w+$ is detected in any appsettings.json (partial if missing)
  C4: every failure-mode section in knowledge_*.md has the 5 template fields (code/trigger/symptom/fix/by-design) (warn if missing)
  Emit each S1/S2/S7 failure AND S8-resolved-dps-not-promoted failure into `surface_layer_violations[]`; S3/S4/S5/S6/S8-warn/C1/C2/C3/C4 into `surface_layer_warnings[]`.
  Same-short-different-expansion under S6 emits to violations[] with severity `partial`.

V-5  Phase readiness recompute
  Same logic as scan-init sub-commands — recompute phase_readiness for all phases.

V-6  Write verify-report.md
  Sections: summary, fingerprint_diff, coverage_diff, legacy, schema_violations,
            concerns_missing_folders, concerns_stale, concerns_summary,
            phase_readiness_changes
```

### Verify result classification

| Result | Condition |
|---|---|
| `pass` | No fingerprint drift AND no "fingerprint never computed" (see below), coverage_pct ≥ 0.95, no legacy, no schema violations, every folder has `_concerns.yaml`, no stale concern locations, no surface-layer violations (S1/S2/S7/S8-resolved-dps in surface-layers.md), no S6 same-short-different-expansion |
| `partial` | coverage_pct ≥ 0.80 OR only `low`-impact issues OR `_concerns.yaml` missing in ≤1 folder OR surface-layer warnings only (S3-S6, S8-warn, C1-C4) OR C3 catalog missing |
| `fail` | coverage_pct < 0.80 OR legacy present OR schema violations exist OR `_concerns.yaml` missing in ≥2 folders OR surface-layer violations exist (S1/S2/S7/S8-resolved-dps) |

Open entries in `_concerns.yaml` DO NOT cause `fail` on their own — they are expected output of a healthy scan. Stale `location` (pointing to deleted file or out-of-range line) DOES count toward `fail` (signals the scan is out of date).

Severity × confidence of open entries is reported in `verify-report.md` for triage but does NOT change the result classification.

Only `pass` permits `--establish-baseline`.

**"Never computed" blocks `pass` too.** The table used to name only *drift*, so a store whose
fingerprints were all placeholders could read as `pass` while nothing had actually been
compared. An unanswerable check is not a passed check. An explicit `fingerprint_pending` (with
its reason) counts as `partial`, not `fail` — it is an honest statement of a known gap.

### `--establish-baseline` flag

```
0. REFUSE placeholders. For each artifact group with source_globs, if the stored fingerprint
   is neither `sha256:<64-hex>` nor an explicit `fingerprint_pending`, stop and say so.
   A first baseline established with placeholder fingerprints makes V-1 unanswerable ever
   after. A gate that accepts a fake value teaches the next run that the value does not matter.
1. Run verify steps V-1 through V-5
2. If result != pass → emit error, do NOT write baseline. Print actionable list.
3. If pass:
   - For each repo in projects.yaml.repos:
       Read git HEAD commit + branch
       Count files under source_globs
   - Compute fingerprints (already done in V-1)
   - Write baseline: block to _index.yaml per agent-docs-layout.md schema
   - Set baseline.status: verified
   - Reset drift_since_baseline: [] (the list is now empty by definition)
   - Emit: "Baseline established at <iso>. From now on, drift will be tracked."
```

### verify-report.md format

```markdown
# scan-init verify report

Date: <iso>
Project: <name>
Result: pass | partial | fail | blocked
Scope: <n> source files walked across <m> repos · <k> index entries read
Not verified: <artifacts with no source_globs · excluded dirs · repos skipped and why>

## Summary
- Fingerprint drift: <n> artifacts
- Coverage: <pct>% — **<covered>/<total> files** (uncovered: <n>, orphan: <n>)
- Legacy layout: <found-or-clear>
- Schema violations: <n>

## Fingerprint drift
| Artifact | Stored | Computed | Status |
|---|---|---|---|
| code | <stored> | <computed> | drift |

## Coverage diff (code)
- Shard format detected: namespace_based | entity_based | mixed
- Orphan identifiers (in index, not in source), grouped by kind:
    namespace: <list>
    service:   <list>
    enum:      <list>
    entity:    <list>
- Uncovered files (in source, not in index): <list>

## Legacy layout
- agent-index/: <n> files → recommend migrate or delete

## Schema violations
- domain/TaskEntity.yaml: missing field `lifecycle`

**Preflight the source walk before computing any coverage number:**

```
python _shared/check-scope.py glob <repo_root> <source_glob> [<source_glob>...]
python _shared/check-scope.py reconcile <files_walked> <files_classified> "source files"
```

Exit 2 → the walk or the classification is broken; report `blocked` and fix it before writing a report.

**Coverage is `n/a`, never `100%`, when the denominator is zero.** Per
`_shared/measurement-integrity-protocol.md`: a source walk that matched 0 files (bad `source_globs`, wrong
repo root, an exclusion rule swallowing the tree) produces 0 uncovered / 0 total — which prints as perfect
coverage and a `pass`. If `<total> == 0` the result is **`blocked`**; fix the walk and re-verify. Same for
`<k> index entries read == 0`. State both numerators and denominators always, so the empty case cannot be
mistaken for the clean one at a glance.

## Concerns
- Missing `_concerns.yaml`: code/, db/, domain/, build/, conventions/  (5 folders)
- Stale entry locations: <n>
- Open entries by folder × type:
    code: 17  (concern: 4, smell: 8, risk: 3, knowledge-gap: 1, decision-log: 1)
    db:    3  (concern: 1, risk: 2)
    domain: 5 (concern: 3, smell: 1, decision-log: 1)
    build: 0
    conventions: 2 (smell: 2)
- Severity × confidence (across all folders):
                hunch   likely   confirmed
       high       1        2         3       ← top of triage queue
       medium     4        6         5
       low        2        3         1

## Phase readiness changes
| Phase | Before | After |
|---|---|---|
| 7 | ready | not-ready (domain schema violation) |
```

---

## scan-drift check

Detects all drift events since `baseline.established_at` and appends them to `drift_since_baseline` in `_index.yaml`. Idempotent — running twice without new changes produces no new entries.

**Precondition:** `baseline:` block must exist. If missing → emit "No baseline established. Run `scan-init verify --establish-baseline` first." and exit.

### Drift detection steps

```
D-1  Read baseline block from _index.yaml
     If missing → exit with message above.

D-2  Source change detection (per repo)
  For each repo in baseline.repos:
    Current commit = git -C <repo-path> rev-parse HEAD
    If current_commit != baseline.repos.<repo>.commit:
      files_changed = git -C <repo-path> diff --name-only <baseline-commit>..HEAD | wc -l
      commits_ahead = git -C <repo-path> rev-list <baseline-commit>..HEAD --count
      contains_migration = git -C <repo-path> diff --name-only <baseline-commit>..HEAD | grep -E "Migration|_migration\.sql"
      severity: per agent-docs-layout.md severity rules
      proposed_action:
        if severity=high AND contains_migration → "scan-init db --force && scan-init code --force"
        else if severity=high → "scan-init code --force"
        else → "scan-update code"
      Append drift entry (skip if same repo+commits_ahead already exists with status=open)

D-3  Skill version detection
  Current scan-init version = read from scan-init/SKILL.md header
  If current != baseline.scan_init_version:
    Compare semver: major bump → high, minor with breaking → medium, minor without → low
    breaking_changes = grep release notes / CHANGELOG (best-effort; agent may add manually)
    proposed_action:
      if severity=high → "scan-init all --force && scan-init verify --establish-baseline"
      else → "scan-init <affected-subcmd> --force"
    Append drift entry (skip if same from→to already exists)

D-4  Schema-source drift (artifact fingerprint vs source fingerprint)
  Reuse logic from `scan-init verify V-1` but without writing verify-report.
  If any artifact has fingerprint drift NOT explained by an existing source_change entry:
    type: schema_change
    severity: high (schema-level drift is always high)
    proposed_action: "scan-init <artifact-name> --force"
    Append drift entry

D-5  Recompute baseline.status
  If any open drift entry has severity=high → baseline.status: pending_reverify
  Else if any open drift entry has severity=medium → baseline.status: partial
  Else → baseline.status: verified

D-6  Print summary
```

### Output

```
scan-drift check — baseline 2026-05-13T15:00:00 (8 days ago)

  drift-001  source_change  repo=acme-api-task  12 files  medium
             → scan-update code

  drift-002  skill_change   scan-init 2.0.0 → 2.1.0  high
             → scan-init all --force && scan-init verify --establish-baseline

Baseline status: pending_reverify (1 high-severity drift open)
Run: scan-drift resolve <drift-id>  to address each entry.
```

If no new drift → "No new drift since last check. Baseline status: verified."

---

## scan-drift resolve

Runs the `proposed_action` of a single drift entry. On success, marks the entry `status: processed`.

```
R-1  Read drift entry from _index.yaml.drift_since_baseline by id
     If not found → error.
     If status != open → emit warning and exit (no-op).

R-2  Print proposed_action and ask user to confirm (single y/n).
     (User has approved this drift's plan once; do not re-prompt sub-commands.)

R-3  Execute proposed_action as a shell command.
     If multi-step (chained with &&) → fail-fast on first failure.

R-4  On success:
       Set drift_entry.status: processed
       Set drift_entry.processed_at: <iso>
       Set drift_entry.processed_by: <proposed_action>
     On failure:
       Leave status: open
       Append note to drift_entry.notes with failure summary

R-5  Recompute baseline.status (per D-5 logic).
```

User can also manually mark `status: dismissed` if a drift is intentionally ignored — `scan-drift refresh-baseline` accepts both `processed` and `dismissed` as "closed".

---

## scan-drift refresh-baseline

Bumps `baseline.established_at` to now, after all drift entries are closed. Re-runs `scan-init verify` to confirm the new baseline still passes 100%.

```
F-1  Read drift_since_baseline.
     If any entry has status=open → block. Emit list of open entries. Exit.

F-2  Run `scan-init verify` (without --establish-baseline).
     If result != pass → block. Emit verify-report path. Exit.

     ORDERING TRAP. V-1 compares stored fingerprints against computed ones, but real
     fingerprints are only written at F-3 — AFTER this gate. So when the stored values are
     placeholders, F-2 can never be satisfied by any amount of work, and the loop is
     unbreakable from inside. Fix the stored fingerprints FIRST, as their own step, then run
     refresh-baseline. Do not "solve" it by relaxing F-2.

F-3  Update baseline block:
       established_at: <iso>
       established_by: "scan-drift refresh-baseline (run #<n>)"
       status: verified
       scan_init_version: <current>
       repos: <snapshot current HEAD commits + file counts>
       artifacts_locked: <snapshot current fingerprints>
       notes: "Refreshed after processing <n> drift entries (<n-source>, <n-skill>, <n-schema>)"

F-4  Archive processed drift entries:
     Move drift_since_baseline[] where status in (processed, dismissed)
       → _audits/drift-archive-<baseline-date>.yaml
     Reset drift_since_baseline: [] in _index.yaml

F-5  Emit summary.
```

The archived file preserves the full audit trail of what changed between baselines.
