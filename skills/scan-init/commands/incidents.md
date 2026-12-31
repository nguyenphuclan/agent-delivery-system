# scan-init: incidents

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

| Part | When |
|---|---|
| Signature, Required config, JQL queries | the start |
| Extraction algorithm, Extraction prompt | the mining |
| incidents.yaml schema | you write the file |
| Fingerprint, _concerns.yaml, scan_state.json | after the write |
| Edge cases, What it must NEVER do | before you report |

## scan-init incidents

Auto-mines resolved Jira bug/hotfix tickets into a structured incident library. Agent reads this **before** forming hypotheses on any bug-class ticket.

**Source**: Jira via MCP (`searchJiraIssuesUsingJql` + `getJiraIssue`). NOT file-based.

**Output**:
```
public-project-docs/<project>/incidents/
  incidents.yaml                  ← master list (tier 1 + tier 2 merged)
  _concerns.yaml                  ← agent observations during mining
  incidents_scan_state.json
```

### Sub-command signature

```
scan-init incidents [--tier1-only | --include-deep-archive] [--force]
```

- Default: tier 1 (last 12 months) FULL extraction
- `--include-deep-archive`: also mine tier 2 (12-24 months) with SHALLOW extraction
- `--tier1-only`: explicit opt-out of tier 2 (same as default; flag exists for clarity)
- `--force`: skip stale check

**Note**: tier 2 implementation is staged — initial release ships tier 1 only. Pass `--include-deep-archive` after tier 2 support lands. Sections marked `[TIER 2 — not yet implemented]` below are spec-only.

### Required config (read from `_config/projects.yaml`)

```yaml
projects:
  <name>:
    jira:
      cloud_id: <site>.atlassian.net           # required
      project_key: <KEY>                       # required
      incident_components: [...]               # optional — empty = all components
      valid_resolutions: [Done, Fixed]         # optional, default shown
      incident_issue_types: [Bug, Hotfix, Incident]  # optional, default shown
```

If `jira:` block is missing → emit error "scan-init incidents requires `jira:` block in projects.yaml" and exit. Do not fall back to mining without auth.

### JQL queries

**Tier 1 (12 months, FULL extraction)**:
```
project = "<project_key>"
AND issuetype in (<incident_issue_types>)
AND status in (Done, Closed, Resolved)
AND resolution in (<valid_resolutions>)
AND resolved >= -365d
ORDER BY resolved DESC
```

If `incident_components` is non-empty, append: `AND component in (<list>)`.

**Tier 2 (12-24 months, SHALLOW extraction) — [TIER 2 — not yet implemented]**:
```
project = "<project_key>"
AND issuetype in (<incident_issue_types>)
AND resolved >= -730d AND resolved < -365d
AND (priority in (High, Critical, Blocker) OR labels = "recurring" OR labels = "hotfix")
ORDER BY resolved DESC
```

### Extraction algorithm

```
I-1  Read projects.yaml → jira config. If missing → error and exit.

I-2  STALE CHECK (skipped when --force)
     Read _index.yaml → artifacts.incidents.fingerprint + last_updated
     Compute current fingerprint (see "Fingerprint" below)
     If matches AND last_updated < 14 days → emit "FRESH, skip" and exit

I-3  RESUME CHECK
     Read incidents/incidents_scan_state.json (if exists)
     If status == in_progress → resume from last_processed_key
     Else fresh start.

I-4  TIER 1 EXTRACTION (paginated, 50/page)
     Page through JQL results using searchJiraIssuesUsingJql.
     For each ticket key in page:
       I-4.1  If key in incidents.yaml AND ticket.updated matches stored → skip (already extracted)
       I-4.2  Fetch full ticket via getJiraIssue(responseContentFormat: markdown)
       I-4.3  Combine description + all comment bodies → context
       I-4.4  If len(context) < 200 chars:
                Append to scan_state.skipped_thin: [key]
                Append _concerns.yaml entry of type=knowledge-gap (see template)
                Continue to next ticket
       I-4.5  Run LLM extraction with prompt in §"Extraction prompt" below
       I-4.6  Append extracted entry to incidents.yaml (tier: 1)
       I-4.7  Update scan_state.json: last_processed_key, status: in_progress
       I-4.8  Every 10 tickets → flush incidents.yaml to disk (no buffering)

I-5  TIER 2 EXTRACTION (only if --include-deep-archive)
     [TIER 2 — not yet implemented]
     When implemented: same loop, but use shallow-extraction prompt and write tier: 2 entries.

I-6  BUILD INDEXES (run after all extraction)
     Read full incidents.yaml back.
     Compute three index blocks:
       indexes.by_component:     map component → [ticket_id, ...]
       indexes.by_keyword:       union of similar_pattern_keywords across tier-1 entries
       indexes.by_fix_layer:     map {code, infra, external, hybrid} → [ticket_id, ...]
       indexes.high_recurrence_risk: [ticket_id, ...]  where recurrence_risk == high
     Rewrite incidents.yaml with indexes block appended.

I-7  PATTERN DETECTION → concerns
     For each keyword appearing in ≥3 tier-1 entries:
       Append _concerns.yaml entry of type=concern:
         "Pattern '<kw>' appears in N tickets — consider heuristics/<area>.md write-up"
     For each fix_layer == infra count >= 3:
       Append _concerns.yaml entry: "Infra-layer fixes recurring — topology.yaml may help locate root cause"

I-8  WRITE _index.yaml UPDATE
     artifacts.incidents: { path, last_updated: now, fingerprint, status: fresh,
                            tier1_count: N, tier2_count: M, jira_project: KEY,
                            required_by: [], optional_for: [5, 6, 7, 9] }
     Recompute phase_readiness.

I-9  LIVE-SYNC
     Call: doc-manager live-sync incidents/incidents.yaml edit|create
     Call: doc-manager live-sync incidents/_concerns.yaml edit|create

I-10 MARK DONE
     scan_state.json.status = done
```

### Extraction prompt (tier 1)

Used in step I-4.5. The agent runs this prompt over each ticket's context.

```
You are extracting structured incident knowledge from a resolved Jira ticket.

INPUT:
  Ticket: <key>
  Title: <summary>
  Resolution: <resolution>
  Components: <components>
  Priority: <priority>
  Description: <description>
  Comments (chronological): <comments>

TASK: extract the following fields. Output VALID YAML matching the schema below.
If a field cannot be determined from the ticket text, write `null` (do NOT fabricate).

FIELDS:
  symptom_1line: One sentence describing what users/system observed. NOT the cause.
  root_cause: 2-4 sentences explaining the underlying mechanism. If the ticket
              never explains the root cause, write "Not stated in ticket".
  root_cause_1line: One sentence summary of root_cause.
  fix_layer: Where the fix lived — one of:
    - code: app source code change
    - infra: config, IaC, k8s manifest, broker/DB settings, deploy yaml
    - external: vendor / 3rd-party API / customer-side change
    - hybrid: code change PLUS one of the above
  fix_summary: 2-3 sentences describing what changed. null if unclear.
  fix_commit: SHA or PR link if explicitly mentioned in comments/description.
  fix_repos: List of repo names mentioned in the ticket text. Empty list if none.
  recurrence_risk: One of:
    - high: root cause is structural/architectural (will re-occur unless redesigned)
    - medium: config drift could re-introduce
    - low: one-off (typo, bad data, specific user error)
  related_tickets: List of ticket keys referenced in ticket text (e.g. "see PROJ-2006").
  similar_pattern_keywords: 3-8 LOWERCASE keywords future agents could grep.
    Prefer domain terms (rabbitmq, ack, deadlock, prefetch) over generic (bug, error).
  lessons: 1-3 bullets, each in form "<noun phrase> — <what's surprising/non-obvious>".
    Skip entirely (empty list) if no genuine lesson; do not pad.
  confidence: One of:
    - confirmed: root cause clearly stated + fix clearly identified
    - likely: inferred from comments but text supports it
    - hunch: extraction is best guess; ticket was ambiguous

CONSTRAINTS:
  - Better to set confidence=hunch and write null than to fabricate.
  - If the ticket was reopened/discussed extensively in comments, the FINAL comment's
    explanation usually has the real root cause — weight it more than the description.
  - similar_pattern_keywords must be valuable for grep — skip generic words.

OUTPUT FORMAT (YAML, no other text):
  symptom_1line: <...>
  root_cause: <...>
  root_cause_1line: <...>
  fix_layer: <code | infra | external | hybrid>
  fix_summary: <...>
  fix_commit: <... or null>
  fix_repos: [<...>]
  recurrence_risk: <high | medium | low>
  related_tickets: [<...>]
  similar_pattern_keywords: [<...>]
  lessons:
    - <...>
  confidence: <confirmed | likely | hunch>
```

### incidents.yaml schema

```yaml
# Auto-generated by scan-init v2.x.x — incidents sub-command
# Last updated: <ISO>
# Project: <project_key>
# Tier 1 window: -365d
# Tier 2 window: -730d to -365d   (only if --include-deep-archive ran)
# Total entries: <N>  (tier1: <n1>, tier2: <n2>)

incidents:
  - id: <PROJECT>-<num>
    tier: 1                         # 1 = full extraction, 2 = shallow (deep archive)
    resolved_at: <YYYY-MM-DD>
    components: [<...>]
    labels: [<...>]
    priority: <Normal | High | Critical | Blocker>
    issuetype: <Bug | Hotfix | Incident>
    jira_updated: <ISO>              # used for re-scan dedupe (skip if unchanged)

    summary: <ticket title>
    symptom_1line: <...>
    root_cause: |
      <multi-line root cause>
    root_cause_1line: <...>

    fix_layer: <code | infra | external | hybrid>
    fix_summary: <...>
    fix_commit: <sha or PR url or null>
    fix_repos: [<...>]

    recurrence_risk: <high | medium | low>
    related_tickets: [<...>]
    similar_pattern_keywords: [<lowercase, ...>]
    lessons:
      - <noun phrase — what's non-obvious>

    confidence: <confirmed | likely | hunch>

# ───── INDEXES (rebuilt at end of every scan run) ─────
indexes:
  by_component:
    <Component>: [<ticket_id>, ...]

  by_keyword:
    <keyword>: [<ticket_id>, ...]

  by_fix_layer:
    code:     [<...>]
    infra:    [<...>]
    external: [<...>]
    hybrid:   [<...>]

  high_recurrence_risk: [<ticket_id>, ...]
```

### Fingerprint

```
1. Run lightweight JQL count query for tier 1 window:
     project = "<key>" AND issuetype in (...) AND status in (Done, Closed, Resolved)
     AND resolution in (<valid_resolutions>) AND resolved >= -365d
   → get list of (key, updated) tuples
2. fingerprint = sha256(sorted("<key>:<updated>" for each tuple))
```

Stale = new ticket resolved OR existing ticket re-updated since last scan.

### _concerns.yaml entries (specific to incidents)

Use the same schema as other folders (see `_shared/agent-docs-layout.md`). Dominant types for this folder:

**Template — thin ticket**:
```yaml
- id: c-<n>
  type: knowledge-gap
  location: jira:<PROJECT>-<num>
  description: "Ticket body + comments under 200 chars — could not extract structured incident"
  severity: low
  confidence: confirmed
  status: open
```

**Template — recurring pattern (built in step I-7)**:
```yaml
- id: c-<n>
  type: concern
  location: incidents.yaml
  description: "Keyword '<kw>' appears in <N> tier-1 incidents — consider authoring heuristics/<area>.md"
  severity: medium
  confidence: likely
  status: open
  related_tickets: [<ids>]
```

**Template — infra-layer recurrence**:
```yaml
- id: c-<n>
  type: concern
  location: incidents.yaml
  description: "<N> tier-1 fixes were infra-layer. Topology mapping may surface root causes earlier."
  severity: medium
  confidence: likely
  status: open
```

### scan_state.json structure

```json
{
  "status": "in_progress",
  "started_at": "<ISO>",
  "tier1": {
    "jql_total": 137,
    "processed_count": 42,
    "last_processed_key": "PROJ-2009",
    "skipped_thin": ["PROJ-2008", "PROJ-2007"],
    "extraction_errors": []
  },
  "tier2": {
    "enabled": false
  }
}
```

### Edge cases & decisions

| Case | Handling |
|---|---|
| `jira:` block missing in projects.yaml | Error + exit (no silent fallback) |
| Ticket fetched but description + comments < 200 chars | Skip, append knowledge-gap concern |
| Ticket resolved as Duplicate / Won't Fix / Cannot Reproduce / Incomplete | Filtered at JQL level (won't be fetched) |
| MCP tool rate-limit / 429 | Backoff 30s, retry up to 3x. On final failure → set status: in_progress, save progress, exit with message "Resume with `scan-init incidents` to continue" |
| Same ticket already in incidents.yaml with same `jira_updated` | Skip (incremental scan) |
| Same ticket already in incidents.yaml but `jira_updated` differs | Re-extract, overwrite entry |
| Multiple tickets with same root cause (linked cluster) | Each gets own entry; relationship captured via `related_tickets` |
| Ticket text mentions Slack/Confluence link as "real" context | Extract what's in ticket; mark `confidence: hunch`; note in `lessons` that context is external |
| `priority` field null | Treat as Normal; tier-2 filter won't pick it up anyway |
| `components` list null/empty | Set components: []; entry still valid, won't appear in by_component index |

### What scan-init incidents must NEVER do

- Write to incidents.yaml without LLM extraction (no shortcut paths)
- Skip the confidence field — extraction quality is critical for downstream usage
- Re-fetch already-extracted tickets unless `jira_updated` differs (waste)
- Fabricate root_cause when the ticket doesn't explain — write "Not stated in ticket" or null
- Run without `jira:` block in projects.yaml (silently degrading is misleading)
