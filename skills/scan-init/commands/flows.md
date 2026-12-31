# scan-init: flows

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

| Part | When |
|---|---|
| Signature, preconditions, Discovery strategy | the start |
| Extraction algorithm | the scan itself |
| business_flows.yaml schema | you write the file |
| Fingerprint, scan_state.json, _concerns.yaml | after the write |
| Edge cases, What it must NEVER do | before you report |

## scan-init flows

Builds a flow-centric registry of business flows for the project — the unit of business value developers actually think in. Answers: *"What flows exist? Each flow has which triggers? Reaches which effects? Has which past incidents? Where are the known gates?"*

**Purpose:** consumed by `do-ticket` Phase 6c (flow-gate) to detect tickets that touch business flows with `health != ok` OR `known_gates[]` and proactively route them to `domain-problem-solver` for a deep `flow-trace` BEFORE plan. Replaces the "wait for FM-3X-SAME-ROOT during implement" recovery pattern.

**Why flow-centric** (vs the earlier field-centric lifecycle approach, deprecated 2026-05-14):
- Developers describe tickets in flow terms ("rerouting doesn't fire", "notification missed"), not field terms
- A flow has ~3-5 triggers + 1 expected effect — small graph, easy to reason about
- Most field-level cascade info is already in code/domain_index + topology + incidents — don't duplicate
- Flow registry is small (~10-30 entries per project) and stable; lifecycle would have been 100s of fields

**Source**:
- `{project_docs}/code/domain_index.yaml` (services + controllers + dispatchers)
- `{project_docs}/domain/_index.yaml` + `_relationships.yaml` (entity relationships → flow boundaries)
- `{project_docs}/topology/topology.yaml` (RabbitMQ pubsub edges → async flow boundaries)
- `{project_docs}/incidents/incidents.yaml` (past bugs grouped by flow keyword → past_incidents per flow)
- App code repos for entry handler verification

**Output**:
```
public-project-docs/<project>/flows/
  business_flows.yaml              ← per-flow registry: triggers × effects × anchors × health × known_gates (THIS sub-command owns it)
  _concerns.yaml                   ← agent observations during scan
  flow_scan_state.json
  flow_index.yaml                  ← NOT owned here: index of the flow_*.md how-to recipes (`procedures:`).
                                     This sub-command only keeps its `business_flows_ref:` line pointing at business_flows.yaml.
```

**Two files, two owners — never merge them.** Readers (do-ticket 6c, DPS flow-trace, enrich-requirements) find the business flows through `flow_index.yaml` `business_flows_ref:`. A legacy project whose `flow_index.yaml` holds `flows:` itself: move those flows to `business_flows.yaml` on the next run (user confirms), leave `procedures:` in place, add the ref.

### Sub-command signature

```
scan-init flows [--flow=<id>] [--force]
```

- Default: scan-and-update all flows; new flows propose-and-confirm with user (Tier 2)
- `--flow=<id>`: scan a single flow only (faster — useful when one flow gained a new trigger channel)
- `--force`: skip stale check

### Required preconditions

| Precondition | Action if missing |
|---|---|
| `{project_docs}/code/domain_index.yaml` status == fresh | Error + exit: "scan-init flows requires fresh code artifact. Run `scan-init code` first." |
| `{project_docs}/domain/_index.yaml` exists | Error + exit: "scan-init flows requires domain artifact. Run `scan-init domain` first." |
| `{project_docs}/topology/topology.yaml` | OPTIONAL — if present, used to derive async flow boundaries (RabbitMQ publishers → consumers) |
| `{project_docs}/incidents/incidents.yaml` | OPTIONAL — if present, used to attach `past_incidents[]` per flow |

### Discovery strategy

This is **NOT a full code scan** — flows are inherently business-level. Mix three sources to propose flows, then user confirms:

1. **Topology edges** (async flows): every RabbitMQ queue with stable publishers + consumers AND a recognizable business name (e.g. `Sync*`, `Send*`, `*Routing*`) → candidate flow.
2. **Domain relationships**: `domain/_relationships.yaml` chains (e.g. `CHAIN-INC-1`, `CHAIN-SVC-1`) → candidate flow.
3. **Past incidents grouped by keyword**: incidents with shared `similar_pattern_keywords` (≥3 incidents) → candidate flow.
4. **Code clusters**: controllers with naming pattern `*FlowController` → confirmed flows.

For each candidate, propose to user with one-line description + detected anchors. User confirms / edits name / skips. Then deep-fill the entry by querying domain + code + topology + incidents for the confirmed flow.

### Extraction algorithm

```
FL-1  STALE CHECK (skipped when --force)
      Read _index.yaml → artifacts.business_flows.fingerprint + last_updated
      (artifacts.flows is the procedure index — not this sub-command's entry)
      If matches AND last_updated < 30 days → emit "FRESH, skip" and exit

FL-2  PRECONDITION CHECK
      Verify code + domain artifacts. Fail per "Required preconditions" table.

FL-3  CANDIDATE DISCOVERY
      Source 1: glob {project_docs}/topology/queues[] — for each queue with named pubsub pair, derive candidate flow id from queue name (e.g. SYNC_ORDER_STATUS_JOB → order-status-sync)
      Source 2: read {project_docs}/domain/_relationships.yaml — each chain → candidate flow
      Source 3: scan {project_docs}/incidents/incidents.yaml.indexes.by_keyword for keywords appearing in ≥3 incidents → candidate
      Source 4: grep code shards for "*FlowController" classes → candidate (these are confirmed flows by naming convention)
      
      Deduplicate by candidate id. Compute candidate.source_signals list.

FL-4  USER CONFIRMATION (Tier 2 — required for new flows)
      For each candidate not yet in business_flows.yaml:
        Show: id, one-line description (derived from source signals), source_signals, suggested anchor handlers
        Ask: "Confirm / Rename / Skip / Edit description"
      For each existing flow in business_flows.yaml:
        If source signals changed (new trigger detected, new incident linked, health changed):
          Show diff, ask user to acknowledge/edit

FL-5  PER-FLOW DEEP FILL
      For each confirmed flow F:
        FL-5.1  TRIGGERS: list all entry handlers
          For each entry handler (from code shards + topology consumers + controller scan):
            Capture: id, description, channel (api/gui/rabbitmq/scheduled), entry_handler (class + file:line)
        
        FL-5.2  EFFECTS: list what the flow does (end states)
          Derive from incidents + domain shards + handler analysis:
            - DB changes (status transitions, new rows)
            - Outbound publishes (RabbitMQ queues)
            - Cascading flow calls (related_flows)
        
        FL-5.3  CODE ANCHORS:
          - sync_entry: the synchronous controller/service that performs the flow inline
          - async_entry: the publisher class that hands off to async chain
          - invariant_owner: the file where the core business rule lives (often the executor that respects the rule)
        
        FL-5.4  RELATED entities + flows:
          - related_entities: union of entities touched by triggers + effects
          - related_flows: flows whose effects this flow's triggers depend on, OR flows that consume this flow's effects
        
        FL-5.5  INVARIANTS:
          - From domain/<entity>.yaml#invariants for each related entity → rule_ids
        
        FL-5.6  PAST INCIDENTS:
          - Search incidents.yaml for tickets with similar_pattern_keywords matching the flow id/aliases
          - List ticket IDs
        
        FL-5.7  HEALTH + KNOWN GATES:
          - health: "ok" by default. Set to "degraded" if past_incidents has recurrence_risk=high entry, OR if a known_gate exists.
          - known_gates: walk anchor handlers for these patterns:
            - silent-overwrite: handler reassigns inbound value with stored value (e.g. `form.X = existing.X`)
            - conditional-guard: publish/dispatch gated by an inferred condition (`if (...) publish(...)`)
            - early-return: `if (input == null) return;` before reaching downstream
            - missing-wire: handler defined but never registered in DI / never called
          - If matched, write known_gate with id, description, location, related_ticket (if past incident matches)
        
        FL-5.8  COMPLEXITY:
          - Compute from: number of triggers, number of related_flows, number of repos touched
          - high: ≥4 triggers OR ≥3 related_flows OR ≥3 repos
          - medium: ≥2 triggers OR ≥2 related_flows OR exactly 2 repos
          - low: otherwise
        
        FL-5.9  WRITE flow entry to business_flows.yaml (incremental)

FL-6  REBUILD INDEXES (at end of all flows)
      indexes.by_keyword: map keyword (from flow id + aliases) → [flow_ids]
      indexes.by_entity: map entity → [flow_ids it appears in]
      indexes.by_health: { ok: [...], degraded: [...], broken: [...] }
      indexes.high_complexity: [flow_ids with complexity == high]

FL-7  WRITE _index.yaml update + the pointer
      artifacts.business_flows: { path: flows/business_flows.yaml, concerns: flows/_concerns.yaml,
                          last_updated: now, fingerprint, status: fresh,
                          flow_count: N, degraded_count: D, broken_count: B, known_gate_count: G,
                          required_by: [], optional_for: [6, 9] }   # counts counted from the written file
      Leave artifacts.flows (procedure index) as it is.
      flows/flow_index.yaml: make sure it has `business_flows_ref: flows/business_flows.yaml`.
        Missing file → create it with `kind: procedure_library`, `procedures: {}`, `total: 0` + the ref.
        Never write flows / indexes / procedures into it.

FL-8  LIVE-SYNC + GATE + MARK DONE
      doc-manager live-sync flows/business_flows.yaml edit|create
      doc-manager live-sync flows/_concerns.yaml edit|create
      GATE: python _shared/tools/check_flow_registries.py {project_docs}
        (flow files vs flow_index.yaml vs knowledge.md FLOWS table, AND the business-flow registry)
        exit 1 → fix the drift it names (dead ref, index id that is not a flow, count mismatch,
        concern naming an unknown flow), re-run; exit 2 → report "not measured", never "done".
      scan_state.json.status = done only on exit 0

FL-9  REPORT
      Print summary:
        - Flows registered: N (new: M, updated: U, unchanged: K)
        - Health: <ok: A, degraded: B, broken: C>
        - High complexity: H
        - Known gates pre-recorded: G
```

### business_flows.yaml schema

Living doc → follow `_shared/doc-durability-protocol.md`: write anchors as `{ repo, surface }` (route, queue, table, workflow name), not class + file:line. The `class` / `location` keys in the example below are the older form; readers accept both. Optional per gate: `by_design` (true = intended, a ticket must work with it).

```yaml
# Auto-generated by scan-init v2.x.x — flows sub-command (file: flows/business_flows.yaml)
kind: business_flows
# Last updated: <ISO>
# Project: <name>
# Total flows: <N>
# Degraded: <D>  •  Broken: <B>

flows:
  rerouting:                              # flow id — kebab-case, business-named
    description: "Cancel active OutboundOrder under party A → create new OutboundOrder under party B"
    business_value: "Allow RO/SO to reassign in-flight work to a different assigned vendor without losing context"
    aliases: [reroute, change-assigned-vendor]   # alternate names used in tickets

    triggers:
      - id: t1
        description: "RO sends assignedVendor change via 3rd-party API"
        channel: api                       # api | gui | rabbitmq | scheduled
        entry_handler:
          class: ExternalFormGetter
          location: acme-api-task/.../ExternalFormGetter.cs:105
          repo: acme-api-task
      - id: t2
        description: "Portal user clicks 'Change Assigned Vendor' button"
        channel: gui
        entry_handler:
          class: OrdersV2Controller.ChangeAssignedVendor
          location: acme-api-portal/.../OrdersV2Controller.cs:127
          repo: acme-api-portal
      - id: t3
        description: "Routing Rule admin config change triggers re-evaluation"
        channel: scheduled
        entry_handler:
          class: TBD                       # known gap — anchor not yet identified
          location: TBD

    effects:
      - "Active OutboundOrder under old party transitions to TO_BE_CANCELLED (revision++)"
      - "New OutboundOrder created under new party in RECEIVED state"
      - "RabbitMQ publish: SendInboundOrderToPartner + SendOutboundOrdersToVendor"

    code_anchors:
      sync_entry:
        class: FlowController
        location: acme-api-task/.../FlowController.cs:30
      async_entry:
        class: AssignmentSetter
        location: acme-api-task/.../AssignmentSetter.cs:107
        publishes_to: RoutingModel (queue)
      invariant_owner:
        class: OrderCreateExecutor
        location: acme-api-task/.../OrderCreateExecutor.cs:51
        rule_enforced: "task_assigned_vendors row present = RO-explicit, bypass routing"

    related_entities: [ServiceOrder, InboundOrder, OutboundOrder, OutboundOrderSet]
    related_flows:
      - assigned-vendor-assignment        # parent: just sets the field; rerouting is one of the effects
      - dynamic-workflow                  # async pipeline that invokes rerouting via CreateChildTask
      - contractor-routing                # downstream: new OutboundOrder gets routed to contractor

    invariants_respected:
      - rule_id: IO-CREATE-1              # inbound_order.yaml
        description: "task_assigned_vendor row present = RO-explicit; row absent = re-route fresh"
      - rule_id: OO-UNIQ-1                # outbound_order.yaml
        description: "at_most_one_non_terminal_per_address_within_category"

    past_incidents:
      - id: PROJ-2016a
        kind: revert
        lesson: "Did not respect re-routing invariant → full revert"
      - id: PROJ-2015
        kind: lock-in
        lesson: "Assigned-vendor reassignment via 3rd-party API explicitly disabled at MapDataAsync — must carve out for explicit-field signal"

    health: degraded                     # ok | degraded | broken
    health_reason: "2 known gates block trigger t1 (3rd-party API) from reaching effect"

    known_gates:
      - id: kg-1
        description: "MapDataAsync silently overwrites inbound AssignedVendorId with stored value (PROJ-2015 lock-in)"
        mechanism: silent-overwrite
        location: acme-api-task/.../ExternalApiRouter.cs:315-356
        blocks_trigger: t1
        related_ticket: PROJ-2015
        confidence: confirmed
      - id: kg-2
        description: "AssignmentSetter publish gated on isExistOutboundOrder || shouldGenerateOutboundOrder"
        mechanism: conditional-guard
        location: acme-api-task/.../AssignmentSetter.cs:107-119
        blocks_trigger: t1
        related_ticket: PROJ-2016
        confidence: confirmed

    complexity: high
    complexity_reason: "3 triggers × 2 entry repos × 3 related_flows × async + sync paths"

  notification_send_ro:
    description: "..."
    ...

  three_way_sync:
    description: "..."
    ...

# ───── INDEXES (rebuilt at end of every scan run) ─────
indexes:
  by_keyword:
    rerouting: [rerouting]
    reroute: [rerouting]
    notification: [notification-send-ro, notification-send-vo]
    sync: [three-way-sync, ac-info-sync]

  by_entity:
    ServiceOrder: [rerouting, contractor-assignment, dynamic-workflow]
    InboundOrder: [rerouting, notification-send-ro]
    OutboundOrder: [rerouting, contractor-assignment]

  by_health:
    ok: [contractor-assignment, dynamic-workflow]
    degraded: [rerouting]
    broken: []

  high_complexity: [rerouting, three-way-sync, dynamic-workflow]

# ───── SUMMARY (rebuilt at end of every scan run) ─────
summary:
  flows_registered: <N>
  new_this_run: <M>
  updated_this_run: <U>
  health_distribution: { ok: A, degraded: B, broken: C }
  complexity_distribution: { high: H, medium: M2, low: L }
  total_known_gates: <G>
```

### Fingerprint

```
fingerprint = sha256(
    {project_docs}/code/domain_index.yaml.fingerprint
  + {project_docs}/domain/_index.yaml.fingerprint
  + (topology.yaml.fingerprint if exists else "")
  + (incidents.yaml.fingerprint if exists else "")
)
```

Stale = upstream code, domain, topology, or incidents artifacts changed.

### scan_state.json structure

```json
{
  "status": "in_progress",
  "started_at": "<ISO>",
  "candidates_discovered": 18,
  "user_confirmed": 12,
  "user_skipped": 4,
  "user_pending": 2,
  "flows_done": ["rerouting", "notification-send-ro"],
  "flows_pending": [...],
  "extraction_errors": []
}
```

### _concerns.yaml entries (specific to flows)

Standard schema. Dominant types:

**Template — flow anchor unverified**:
```yaml
- id: c-<n>
  type: knowledge-gap
  location: flows/business_flows.yaml#flows.<id>
  description: "Flow <id> has trigger t<n> with entry_handler: TBD — DPS flow-trace will need to identify it at ticket time"
  severity: low
  confidence: confirmed
  status: open
```

**Template — flow degraded by known gate**:
```yaml
- id: c-<n>
  type: concern
  location: flows/business_flows.yaml#flows.<id>.known_gates
  description: "Flow <id> has known gate <kg-id> blocking trigger <t-id>. Any ticket that touches this trigger MUST address the gate (otherwise repeats PROJ-XXXXX pattern)."
  severity: high
  confidence: confirmed
  status: open
  related_tickets: [<from past_incidents>]
```

**Template — pattern across flows (≥3 share same gate mechanism)**:
```yaml
- id: c-<n>
  type: concern
  location: flows/business_flows.yaml
  description: "<N> flows share mechanism 'silent-overwrite at inbound router' — likely a single architectural fix would resolve all"
  severity: medium
  confidence: likely
  status: open
  related_flows: [<list>]
```

### Edge cases & decisions

| Case | Handling |
|---|---|
| domain artifact missing | Error + exit. Flow scan needs entity registry. |
| topology missing | Run anyway; topology source becomes empty; rely on other 3 sources |
| incidents missing | Run anyway; past_incidents stay empty; health defaults to ok unless other signals say otherwise |
| User skips a candidate | Don't write to business_flows.yaml. Log to scan_state.user_skipped. Next run will re-propose. |
| Flow has trigger with anchor=TBD | Allowed (degraded knowledge). Write a knowledge-gap concern. DPS will derive at ticket time. |
| Two candidates dedupe to same id by accident | List both source_signals; user picks the canonical name. |
| Flow with health=broken (currently doesn't work at all) | Allowed — useful for ticket-time gating to warn user up front. |

### What scan-init flows must NEVER do

- Auto-write a new flow without user confirmation (Tier 2 — flows are business-level, name matters)
- Trace cascades deeper than 1 level around an anchor (that's DPS flow-trace's job)
- Invent triggers — if anchor not found, write TBD + knowledge-gap concern
- Modify code or domain files (read-only scan)
- Default to "complexity: high" — compute from observable signals
