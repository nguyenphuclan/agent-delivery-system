# scan-init: code

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

| Part | When |
|---|---|
| Multi-repo discovery, exclusions, stack | the start of a scan |
| Phase 1, 1.5, 2 | axes, business or technical, the domain scan |
| Writing concerns, scan_state.json | while the scan runs |
| Shard Assignment, Complexity Detection | an entity has no clear shard, or a pattern looks wrong |
| Modules block, Shard file structure, domain_index.yaml | you write the files |
| Re-run rules | the skill version changed |

## scan-init code

Analyzes source code structure across all repos in the project. Produces a unified sharded domain index.

**source_globs**: `**/*.cs`, `**/*.ts` (excluding test projects and generated output)

**Output files:**

```
public-project-docs/<project>/code/
  domain_index.yaml                       ← TOC: services + variability_axes + shard manifest
  domain_index_shared.yaml                ← shared lib entities (cross-service)
  domain_index_<service>_<domain>.yaml    ← one per (service, data_domain) pair
  domain_index_<service>_infra.yaml       ← if infra domains exist in a service
  domain_index_cross_cutting.yaml         ← cross-service concerns (auth, logging, events)
  scan_state.json
```

### Multi-repo discovery

**Do not scan `repos_root` as a single tree.** Read `projects.yaml → repos` map → iterate each repo explicitly.

```
repos:
  shared_lib:       acme-shared-lib        ← scan FIRST (others depend on it)
  api_task:         acme-api-task
  api_portal:       acme-api-portal
  identity:         acme-identity
  frontend:         acme-frontend
```

**Scan order (mandatory):**
1. `shared_lib` repo first — entities defined here are referenced by all other repos
2. Backend `.NET` repos — alphabetical within type
3. Frontend Angular repos — last

If `repos` map is absent from `projects.yaml` → fall back to scanning `repos_root` as a single tree (single-repo mode). Log `scan_state.json.mode: single_repo`.

### Directory Exclusion Rules

**Always excluded:**
```
node_modules/  dist/  build/  bin/  obj/  .angular/
coverage/  .git/  .vs/  .idea/  TestResults/
```

**Agent-judged exclusions:** log to `scan_state.json.agent_excluded_dirs` with reason. Exclude auto-generated code, migration snapshots, seed data, static assets, test fixtures.

### Stack detection (per-repo — runs before Phase 1 for each repo)

For each repo in scan order:
1. Read repo root directory (depth 1)
2. Detect stack: `*.csproj`/`*.sln` → .NET backend; `angular.json` → Angular (single or micro-FE)
3. If Angular: read `angular.json → projects` to determine single vs micro-FE per Angular shell/remote detection rules below
4. Log to `scan_state.json.repos[<service_key>].detected_stack`

### Phase 1 — Variability Axis Detection (global — runs across ALL repos before any domain scan)

Must complete before any repo's domain is classified. Run across all repos simultaneously — system-level axes (cluster, module, role, party, run_mode, env) span services.

Answer: *"What dimensions does this system vary across at the product level?"*

**Naming note:** previously called `project_layers` (pre-2026-05-13). Renamed to `variability_axes` — `layer` was confusable with architectural layers (controller/service/repo). An axis is a dimension along which the system's behavior branches. Values along an axis are mutually exclusive at any given runtime point (e.g. one cluster at a time, one party identity at a time).

**Detection patterns:**

| Pattern | Signal | Conclusion |
|---|---|---|
| Repeated conditional variable | `if (cluster === ...)` in >5 places across >3 files | Cluster axis |
| Module/source branching | `if (module === 'X')` | Module axis |
| Role/permission branching | `if (role === 'PO')` | Role axis |
| Group-specific config files | `cluster-A.config.js`, `contractor.config.json` | Confirms/adds an axis |
| Repeated directory structure | `/Modules/Service/Task`, `/Modules/Fulfillment/Task` | Module axis |
| Environment branching (Angular) | `environment.prod.ts`, `if (environment.production)` | Environment axis |
| Route guard / feature flag (Angular) | `canActivate: [RoleGuard]`, `*ngIf="hasFeature('X')"` | Role/feature-flag axis |

**Axis vs business logic:**
```
NOT an axis: if (status === 'open'), if (count > 10), if (isDeleted)    → local scope
IS an axis:  if (cluster === 'A'), if (module === 'X'), if (role === 'Y') → cross-domain behavior
```

**Low-confidence axis guard:** if any axis has `confidence: low` → do NOT proceed to shard assignment. Instead: *"Axis `<name>` detected with low confidence (only N occurrences across M files). Confirm this is a real system axis, or dismiss? (confirm / dismiss)"*. Dismissed axes are excluded from shard assignment.

**Phase 1 output** → `scan_state.json.detected_axes` (global), and `variability_axes` block in `domain_index.yaml`.

### Phase 1.5 — Business vs Technical Classification (per file)

Decides read depth in Phase 2. Business code must be read line-by-line; technical code can be read at signature level.

**Classification heuristic:**

```
Business if ANY of:
  - File path contains: /Modules/, /Domain/, /Services/, /Controllers/, /Features/, /Workflows/, /Handlers/
  - Class name matches an entity in domain/_index.yaml (or any code shard)
  - Class name ends with: Service, Processor, Handler, Workflow, Validator, Specification, Policy
  - File contains state-machine vocabulary in identifiers: Status, Transition, State, Lifecycle
  - Controller endpoint method (HTTP attribute on method)

Technical if ANY of (and NO business signal above):
  - File path contains: /Infrastructure/, /Configuration/, /Startup, /Migrations/, /Mappers/, /Extensions/, /Helpers/, /Utils/
  - Class derives from: Background[Job|Service|Worker], IHostedService, *Middleware, *Factory, *Provider, *Builder
  - File is generated: header starts with "// <auto-generated>", filename matches *.designer.cs, *.g.cs, *.Generated.cs
  - DTO/Model with only public properties (no methods, no logic)

Ambiguous (no clear signal) → treat as business (safer to read deeply).
```

Log each file's classification to `scan_state.json.repos[<service_key>].file_classifications` (only counts, not full list).

### Phase 2 — Domain Scan (per-repo, in scan order)

For each repo:

**Shard target per repo:**
- `shared_lib` repo → all entities go to `domain_index_shared.yaml`
- Other repos → entities go to `domain_index_<service_key>_<data_domain>.yaml`
- Infra/platform concerns in any repo → `domain_index_<service_key>_infra.yaml`
- Auth, event bus, logging patterns appearing in ≥2 repos → `domain_index_cross_cutting.yaml`

**Scan priority by stack (per repo):**

- **.NET**: `/Models` → `/Services` → `/Controllers` → `/Middleware` → `/Utils` → remaining
- **Angular single**: `core` → `shared` → `features`/`modules` → `environments` → remaining
- **Angular micro-FE**: shell → shared-lib → each remote (each using single-app order)

  **Shell vs remote detection** (read `angular.json → projects` before scanning):
  - Project with `architect.build.options.remotes` → **shell/host**
  - Project with `architect.build.options.exposes` → **remote**
  - Project with neither → **shared-lib** (or standalone app — log to scan_state for user review)
  - If no project has `remotes` key → not a micro-FE; fall back to **Angular single** scan order

**Shared lib entity reference:** when scanning non-shared repos, if a class/type is defined in `shared_lib` → note `defined_in: shared` in the domain block instead of re-describing it. Prevents duplication.

**Per-file loop (within per-directory loop):**
1. Apply Phase 1.5 classification (business | technical | ambiguous)
2. Read depth:
   - **Business or ambiguous** → read full file content
   - **Technical** → read class/function signatures only (only deep-read on contradictory signature)
3. While reading, accumulate entries into `code/_concerns.yaml` along the 3 axes from `_shared/agent-docs-layout.md`:

   **For each finding, pick exactly one `type`:**
   - `concern` — cannot infer *business* intent (magic numbers in business logic, conditional branches without rationale, naming that contradicts behavior)
   - `smell` — code works but deviates from technical best practice (`Thread.Sleep` to wait async, manual JSON parsing where `IConfiguration` fits, reinvented stdlib, exception swallowing)
   - `risk` — code runs correctly today but has latent bug (race, missing `OrderBy` on `First()`, retry without backoff, hardcoded limit that won't scale, missing input validation at boundary)
   - `knowledge-gap` — agent cannot trace whole flow (started but couldn't follow across files/services). Use sparingly — for genuine gaps in agent's own understanding, not for things it could trace given more time.
   - `decision-log` — agent saw explicit rationale in code (comment, commit msg referenced via blame, ADR link) explaining an otherwise-weird choice. Record with `status: recorded`.

   **Then set `severity` (consequence if untouched):** `low` / `medium` / `high`
   **Then set `confidence` (agent certainty):** `hunch` / `likely` / `confirmed`

   These three axes are independent — fill each on its own merits. Do NOT collapse confidence into severity.

4. Assign layer based on Phase 1 results
5. Write domain block to correct shard file (incremental — do not buffer)
6. Detect complexity flags (see below — these are structural antipatterns that go into shard files' `complexity_flags`, NOT `_concerns.yaml`. A complexity flag MAY also become a `_concerns.yaml` entry of `type: smell` or `type: risk` if the agent has location-specific judgment — the two systems coexist)

**Per-directory loop:**
1. Run the per-file loop for every file in the directory
2. Move dir: `pending_dirs` → `scanned_dirs`
3. Update `scan_state.json.repos[<service_key>]` **after every directory**
4. Flush `code/_concerns.yaml` after every directory (incremental write)

### Writing concerns during scan

Each scan sub-command writes to `{output_root}/<folder>/_concerns.yaml`:

All sub-commands write to `{output_root}/<folder>/_concerns.yaml` using the schema in `_shared/agent-docs-layout.md`. Per-folder example matrix (`concern` / `smell` / `risk` / `knowledge-gap` / `decision-log`) is in that same doc — do NOT duplicate it here.

| Sub-command | File | Notes |
|---|---|---|
| `scan-init code` | `code/_concerns.yaml` | All 5 types apply; smells and risks dominate in volume |
| `scan-init db` | `db/_concerns.yaml` | `risk` (missing FK, missing index) and `concern` dominate |
| `scan-init domain` | `domain/_concerns.yaml` | `concern` (unclear invariants) and `decision-log` dominate |
| `scan-init build` | `build/_concerns.yaml` | `risk` (port conflicts) and `concern` dominate |
| `scan-init conventions` | `conventions/_concerns.yaml` | `smell` (inconsistency across repos) and `decision-log` dominate |
| `scan-init incidents` | `incidents/_concerns.yaml` | `knowledge-gap` (tickets too thin to extract) and `concern` (recurring pattern detected ≥3 times) dominate |
| `scan-init topology` | `topology/_concerns.yaml` | `risk` (queue not durable, auto-ack + high prefetch, no DLX) and `concern` (orphan queue, dynamic name) dominate |

**Concern entry format** — see `_shared/agent-docs-layout.md` "Per-folder _concerns.yaml" section. All sub-commands MUST use the same schema.

**De-duplication rule:** Before adding a new entry, check if an entry with the same `(location, type, description)` tuple already exists in the file. If it exists with status in (`open`, `answered`, `acknowledged`, `mitigated`, `recorded`) → skip (do not append). If it exists with status in (`dismissed`, `fixed`, `learned`, `superseded`) → MAY re-add (signal that the issue was previously closed but scan re-detected it; could mean regression or decision no longer applies). See `_shared/agent-docs-layout.md` "Re-scan dedupe by status" for the full table.

**Empty file rule:** If a sub-command runs and finds zero concerns, still write `_concerns.yaml` with an empty `concerns: []` list and updated `last_updated`. The file's presence is what verify checks.

**Write `domain_index.yaml` (TOC) LAST** — after ALL repos complete.

### `scan_state.json` — multi-repo structure

```json
{
  "mode": "multi_repo",
  "detected_layers": [],
  "repos": {
    "shared_lib": { "status": "done", "detected_stack": "dotnet", "scanned_dirs": [], "pending_dirs": [] },
    "api_task":   { "status": "in_progress", "detected_stack": "dotnet", "scanned_dirs": [], "pending_dirs": [] },
    "frontend":   { "status": "pending", "detected_stack": null }
  },
  "agent_excluded_dirs": []
}
```

Resume rule: on restart, skip repos with `status: done`; resume `in_progress` repo from its `pending_dirs`; start `pending` repos fresh.

### Shard Assignment (first-match wins, evaluated per entity)

```
1. Repo = shared_lib                                       → shared shard
2. layer: platform + infra type (kafka, k8s, monitoring)   → <service>_infra shard
3. Same pattern in ≥2 repos (auth, events, logging)        → cross_cutting shard
4. layer: cross-cutting                                    → cross_cutting shard
5. layer: module + has parent                              → same shard as parent
6. domain name matches a data_domain keyword               → <service>_<data_domain> shard
7. (default)                                               → <service>_platform shard
```

Data domain keywords = `known_values` of the `module` layer from Phase 1.

### Complexity Detection

Flag any of these when encountered. Never skip, never force-fit — use `UNKNOWN` for anything unclassifiable.

| Type | Symptom | Risk |
|---|---|---|
| `IMPLICIT_STATE` | `save()`/`emit()`/`dispatch()` with unclear side effects | high |
| `TEMPORAL_COUPLING` | init/load/execute must run in order, not enforced by code | high |
| `SHARED_MUTABLE_STATE` | Single object written by multiple files | high |
| `UNSTABLE_SHAPE` | Same field has different types across callers | medium |
| `HIDDEN_CONVENTION` | Pattern repeats but is undocumented | medium |
| `DEEP_DEPENDENCY` | A→B→C→D chain where changing D breaks A | medium |
| `CLUSTER_BRANCH_EXPLOSION` | Nested if/else across cluster/module/role layers | high |
| `OBSERVABLE_SPAGHETTI` | Long switchMap chains, nested subscribes, 3+ combined streams | high |
| `COMPONENT_GOD_OBJECT` | Component >300 lines, mixes HTTP + state + form + UI | medium |
| `CROSS_REMOTE_COUPLING` | Remote imports another remote's internals | high |
| `CROSS_SERVICE_COUPLING` | Service A directly imports classes from Service B (not via shared_lib) | high |
| `UNKNOWN` | Complex but unclassifiable — set `needs_skill_update: true` | unknown |

**Flag structure:**
```yaml
complexity_flags:
  - type: IMPLICIT_STATE
    location: acme-api-task/services/task/processor.cs:47
    symptom: "save() triggers unclear downstream events"
    risk: high
    service: api_task
```

### High-severity complexity_flag — linked_concern mandatory

If a `complexity_flags` entry in any shard has `risk: high`, it MUST have a `linked_concern: <id>` pointing to a `_concerns.yaml` entry. The agent's structural recognition without a location-specific judgment is suspicious at high-risk level.

```yaml
# OK: high risk with linked_concern
- type: IMPLICIT_STATE
  location: Services/SlaPartyUpdater.cs:39
  risk: high
  linked_concern: c-024

# NOT OK: high risk without linked_concern
- type: TEMPORAL_COUPLING
  location: SlaKpi/KpiCalculator.cs
  risk: high
  # ← missing linked_concern → scan-init MUST emit a warning and create a stub _concerns entry
```

`scan-init` emits a warning if any shard has `risk: high` flags without `linked_concern` after the pass. Agent SHOULD create a stub `_concerns.yaml` entry of `type: concern` with `intent_assessment: hunch` for review.

### Cross-shard severity calibration warning

After each scan run, compute per-shard severity distribution:
- `high_pct = #(severity: high) / #(total entries in shard)`
- Across all shards in the project: compute `median_high_pct`, `max_high_pct`, `min_high_pct`.

If `max_high_pct > median_high_pct + 0.20` OR `min_high_pct < median_high_pct - 0.20` → emit warning: severity calibration may be drifting between shards.

Example (acme state on 2026-05-13):
```
  mock:      0% high (0/10)
  scheduler: 15% high (2/13)
  sla:       27% high (3/11)
  median: 15%, max: 27%, min: 0%
  ⚠ max - median = 12% (OK)
  ⚠ median - min = 15% (OK, near threshold)
```

The agent SHOULD note this in `_index.yaml.artifacts.code.calibration_note` so review can decide whether some shards under-flag or others over-flag.

### Modules block — granularity rule

Shard `modules:` block holds entries that have **behavior**. Pure data-model layers and pure delivery-layer entries do NOT belong here — they're already represented by `namespaces:`.

Split modules into two sub-groups for clarity:

```yaml
modules:
  foundation:
    # Cross-cutting infrastructure that other modules depend on.
    # Each entry has behavior (not just data shape) but is not a business module.
    - name: <module-name>
      description: <one-line>
      ...

  business_modules:
    # Modules that implement business behavior. Most concerns hang off these.
    - name: <module-name>
      description: <one-line>
      parent: <foundation-name> | root       # always set; use `root` if top-level
      ...
```

**What does NOT go in `modules:`:**
- `sla-entity-model` (pure data model — already in `namespaces.Acme.Task.Sla.Entities`)
- `api-controllers` (pure delivery — already in `namespaces.<svc>.Controllers`)
- `error-codes`, `infrastructure` (cross-cutting plumbing — already in namespaces)

**What DOES go in `modules:`:**
- `sla-deadline-calculation` — has the rule evaluation behavior
- `email-to-ticket` — has the IMAP/parse/create pipeline
- `domain-event-tracking` — has the MediatR enrichment behavior

**`parent:` field consistency:** if a shard uses `parent:` at all, every entry in `business_modules:` MUST have a `parent:` (use `parent: root` for top-level). Mixed-presence is forbidden — reader cannot tell "missing parent = top-level" from "missing parent = forgot to set".

### Shard file structure — `scan_metadata:` vs `notes:` separation

Every shard file (`code/domain_index_<service>_*.yaml`) MUST have these two distinct blocks at top level:

```yaml
scan_metadata:
  # Machine-readable. Consumed by downstream skills (do-ticket, verify, drift).
  # Do NOT put domain knowledge here.
  reconciled_at: <iso>
  reverified_at: <iso>      # OPTIONAL — set when a later pass re-reads previously-hunch carry-overs
  legacy_source:
    path: <relative-path>   # null if no legacy folder existed
    scan_date: <iso>        # null if no legacy
  deep_read_files: [<filename>, ...]
  carryover_concerns: [<concern-id>, ...]
  partial_reverify: [<concern-id>, ...]
  recommended_tickets: [<concern-id>, ...]   # high-severity confirmed-intent entries from this shard
  unverified_legacy_findings: <int>          # count of legacy_carryover entries from this shard
  severity_distribution:                     # ADDED 2026-05-13 — agent fills at scan time
    high: <int>
    medium: <int>
    low: <int>
    total: <int>
  test_coverage_gaps:
    - concern_id: <id>
      gap: <one-line description>
  followups:                                 # RENAMED 2026-05-13 from cross_repo_followups
    - concern_id: <id>
      scope: in_repo | cross_repo | external_team
      followup: <one-line>
  tag_inventions: [<tag>, ...]               # log new canonical tag candidates (see agent-docs-layout §Canonical tag vocabulary)

notes:
  # Human-readable. Domain insights about how the service works.
  # Reader opens this when they want to understand the service. Should NOT contain scan metadata.
  - <free-form domain note>
```

**Field rationale:**

- `severity_distribution` (added 2026-05-13): agent computes (high/medium/low/total) at write time. Eliminates the need for downstream skills to recount entries when running cross-shard calibration. Required field, even when total=0.
- `followups` (renamed 2026-05-13 from `cross_repo_followups`): the old name implied cross-repo only. In practice the connector pilot showed agents misclassifying in-repo deferrals (e.g. "didn't grep Startup.cs") as cross-repo. The `scope:` field forces the agent to think — `in_repo` means "I could verify but skipped"; `cross_repo` means "another reconciled-or-stub repo needs check"; `external_team` means "needs human + domain knowledge to resolve".
- `reverified_at` (added 2026-05-13): set when a later pass deep-reads previously-hunch carry-overs. SLA reverify pass 2026-05-13 needed this; spec was implicit until then.

**Why separate metadata from notes:** previously both were mixed in `notes:`. Reader looking for domain understanding had to wade through scan metadata. Downstream skills had no machine-readable handle on `recommended_tickets`. SLA review 2026-05-13 forced this split.

### domain_index.yaml (TOC format — multi-repo)

```yaml
# Auto-generated by scan-init v<Version from the SKILL.md header> — code sub-command
# Last updated: <ISO>
# Mode: multi_repo

services:
  shared_lib:  acme-shared-lib
  api_task:    acme-api-task
  api_portal:  acme-api-portal
  identity:    acme-identity
  frontend:    acme-frontend

variability_axes:
  - name: cluster
    confidence: high
    detected_via: "if (cluster === ...) found 47 times across 12 files in api_task, api_portal"
    values: [A, B, telco, enterprise]

shards:
  shared:              domain_index_shared.yaml
  cross_cutting:       domain_index_cross_cutting.yaml
  api_task_task:       domain_index_api_task_task.yaml
  api_task_infra:      domain_index_api_task_infra.yaml
  api_portal_portal:   domain_index_api_portal_portal.yaml
  identity_auth:       domain_index_identity_auth.yaml
  frontend_task:       domain_index_frontend_task.yaml
```

### Re-run rules (skill version mismatch)

```
Version mismatch (CASE E):
  Re-run Phase 1 → compare new detected_layers with old
  Unchanged layers → re-evaluate each domain block, show diff, wait for confirm on changes
  Changed layers   → notify user, wait for full-reset confirmation before re-scan
  Write domain_index.yaml only after user confirms
```
