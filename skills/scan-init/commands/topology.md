# scan-init: topology

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

| Part | When |
|---|---|
| Signature, Required config | the start |
| Extraction algorithm, grep patterns, Queue name, Consumer attributes | the scan |
| topology.yaml schema, Health flag rules, Cross-link bump | you write the file |
| Fingerprint, _concerns.yaml, scan_state.json | after the write |
| Edge cases, What it must NEVER do | before you report |

## scan-init topology

Builds a cross-repo messaging map: queues, publishers, consumers, queue infrastructure config (when available), dashboards. Closes the "messaging bug needs to look at 4 repos at once" blind spot.

**Source**: app code repos (always) + infra repos (optional — Helm, Terraform, k8s, Grafana). Cross-references `incidents.yaml` for queue↔incident links.

**Output**:
```
public-project-docs/<project>/topology/
  topology.yaml                  ← unified map: queues × {publishers, consumers, declared_in, dashboards, health_flags, cross_links}
  _concerns.yaml                 ← agent observations during scan
  topology_scan_state.json
```

### Sub-command signature

```
scan-init topology [--app-only] [--force]
```

- Default: scan app code + infra repos (if configured)
- `--app-only`: skip infra repos even if configured (faster, less complete)
- `--force`: skip stale check

### Required config (read from `_config/projects.yaml`)

```yaml
projects:
  <name>:
    repos:                  # required — app code repos
      <alias>: <repo-folder-name>
      ...
    infra_repos:            # optional — if all entries null, runs in app-only mode
      helm: <entry>
      terraform: <entry>
      k8s: <entry>
      dashboards: <entry>
    messaging:              # required for app-side scan
      brokers: [rabbitmq, kafka, sqs, servicebus]
      client_libs: [MassTransit, EasyNetQ, RawRabbitMQ.Client, ...]
      extra_attribute_patterns: []   # optional — custom regex
```

Each `<entry>` in `infra_repos` accepts THREE forms:
1. **null / omitted** → not configured, skipped silently
2. **String** (`"folder-name"`) → relative to `paths.repos_root` (`<repos_root>/<folder-name>`)
3. **Map** (`{ path: "<abs>", scan_subdir: "<rel>" }`) → absolute path, optionally restrict scan to a subdirectory (e.g. multi-env deploy repos where `uat/` is the test slice)

**Resolution logic per entry**:
```
if entry is null → skip
if entry is string → resolved_path = repos_root + "/" + entry
                     scan_root = resolved_path
if entry is map  → resolved_path = entry.path  (treated as absolute if it contains / or starts with drive letter)
                   scan_root = resolved_path + "/" + entry.scan_subdir (if scan_subdir set)
                              else resolved_path
```

**The same repo path MAY appear under multiple keys** — common pattern for monorepo deploys that bundle k8s manifests + helm values together. Set both `k8s` and `helm` to the same path; topology dedupes file lists before grep.

If `messaging:` block is missing → emit error "scan-init topology requires `messaging:` block in projects.yaml" and exit.

If `infra_repos:` is missing OR all 4 entries are null → log warning "infra_coverage: none — topology will not capture queue config" and proceed in app-only mode.

**Path validation per entry (Phase 2 start)**:
- If `resolved_path` does not exist on disk → log to `extraction_errors[]`, skip that entry, continue
- If `scan_subdir` set but `<resolved_path>/<scan_subdir>` does not exist → same — error + skip
- If two keys point to same resolved scan_root → scan once, attribute findings to both keys in output

### Extraction algorithm

```
T-1  Read projects.yaml. Validate messaging: block. Detect infra mode:
       infra_mode = "full"  if at least 1 infra_repo has non-null value
                    "none"  if all null or block absent

T-2  STALE CHECK (skipped when --force)
     Compute current fingerprint (see "Fingerprint" below)
     If matches AND last_updated < 10 days → emit "FRESH, skip" and exit

T-3  RESUME CHECK
     Read topology/topology_scan_state.json (if exists)
     If status == in_progress → resume from last_phase
     Else fresh start.

T-4  PHASE 1 — App-side scan (per repo in projects.yaml.repos)
     For each repo in repos:
       Determine repo_root = paths.repos_root + "/" + <repo-folder-name>
       For each *.cs file under repo_root (exclude bin/, obj/, **/Tests/, **/*Tests.cs):
         Grep for client_lib-specific patterns (see "Client lib grep patterns" below)
         For each match:
           Extract queue_name (from string literal, [Queue(...)] attribute, or
             const QueueName binding — see "Queue name extraction" below)
           Classify as publisher or consumer based on call site
           Capture surrounding attributes:
             - Publisher: confirm_mode, mandatory flag, batch size
             - Consumer: ack_mode, prefetch, concurrency, retry policy
             - Queue declaration (if [Queue] attribute on class or in startup)
       Append findings to internal map: queues[<name>].published_by[] / consumed_by[]

     If queue_name cannot be resolved statically (e.g. interpolated string) → add to
       scan_state.dynamic_queue_names with file:line + reason

T-5  PHASE 2 — Infra-side scan (skipped if --app-only or infra_mode == "none")
     Resolve each non-null infra_repos entry per "Resolution logic per entry" above.
     Validate path exists; log to extraction_errors and skip if missing.
     Build a deduplicated set of (key, scan_root) pairs — if helm and k8s point
     to the same scan_root, mark as multi-key but scan files once.

     For each unique scan_root:
       Walk all *.yaml, *.yml, *.json files under it (exclude .git/, node_modules/).
       For each file, run multiple greps in parallel (don't pre-classify by entry key
       — same file may contain helm values AND k8s deployment in one bundled repo):

       Helm-style patterns (helm chart values.yaml, templates/*.yaml, *-helm-values.yaml):
         Grep for: kind: Queue, rabbitmq.queues.<name>:, rabbitmq.config.queues,
                   queues:\n  - name: <name>, queue_definitions
         Extract: durability, ttl, dlx, max_length, x-message-ttl, auto_delete
         Locate file:line for each declaration

       Terraform patterns (*.tf only):
         Grep for: resource "rabbitmq_queue", resource "aws_sqs_queue",
                   resource "google_pubsub_topic", resource "aws_sns_topic"
         Extract config fields per resource type

       k8s patterns (all *.yaml under scan_root):
         Grep for: kind: ConfigMap with RabbitMQ-related keys
         Grep for: kind: Secret with broker URLs (RABBITMQ_URI, AMQP_URL, etc.)
         Grep for: kind: Deployment env vars referencing queue name patterns
                   (UPPER_SNAKE_CASE tokens matching queue names from Phase 1)
         Grep for: kind: ServiceMonitor / PrometheusRule referencing queues
         Grep for: kind: CronJob with broker-related env vars

       Grafana dashboards (*.json):
         Read JSON, extract targets[].expr for Prometheus queries
         Grep for queue names within metric labels (e.g. rabbitmq_queue="...")
         Map dashboard file → queue names it references

     For each declaration found:
       Match queue_name against queues map from Phase 1
       Add to queues[<name>].declared_in[] with:
         - extracted config
         - source_entry_keys: list of infra_repos keys whose scan_root contains this file
           (e.g. ["helm", "k8s"] when same repo declared under both)
       Or queues[<name>].related_dashboards[] for Grafana entries

T-6  PHASE 3 — Cross-link analysis
     For each queue in queues map:
       If has publishers AND consumers AND declared_in → status: complete
       If publishers only, no consumers → orphans.declared_no_consumer
       If consumers only, no publishers → orphans.declared_no_publisher
       If app-side queue but no infra declaration AND infra_mode != "none"
         → orphans.code_no_infra

T-7  PHASE 4 — Health flag generation (per queue)
     Apply rules from "Health flag rules" table below.
     Append each flagged issue to queue's health_flags[] list AND mirror
     high-severity flags to topology/_concerns.yaml as type=risk entries.

T-8  PHASE 5 — Incidents cross-link (skipped if incidents.yaml missing)
     Read public-project-docs/<project>/incidents/incidents.yaml
     For each queue in queues map:
       Search incidents[].similar_pattern_keywords for queue_name lowercased
       Search incidents[].root_cause + symptom_1line for queue_name (case-insensitive substring)
       Collect matching ticket IDs → queues[<name>].cross_links.incidents[]
     For each queue with ≥1 incident cross-link AND a high-severity health_flag:
       Bump that health_flag's severity to high if currently medium
       (real-world history of incidents validates the architectural concern)

T-9  WRITE topology.yaml
     Top-level header comment includes: project, infra_mode, generated_at, total_queues
     Sections:
       queues:              (per-queue full record)
       publishers_index:    (class → queues map for fast lookup)
       consumers_index:     (class → queues map for fast lookup)
       orphans:             (declared_no_publisher / declared_no_consumer / code_no_infra)
       dynamic_queue_names: (unresolved dynamic queue names from scan_state)

T-10 WRITE/UPDATE _index.yaml
     artifacts.topology: { path, last_updated, fingerprint, status: fresh,
                           queue_count: N, high_severity_flags: M, infra_coverage: <mode>,
                           required_by: [], optional_for: [5, 6, 7, 9] }
     Recompute phase_readiness.

T-11 LIVE-SYNC
     Call: doc-manager live-sync topology/topology.yaml edit|create
     Call: doc-manager live-sync topology/_concerns.yaml edit|create

T-12 MARK DONE
     scan_state.json.status = done
```

### Client lib grep patterns

| Library | Publisher patterns | Consumer patterns | Queue name source |
|---|---|---|---|
| MassTransit | `IPublishEndpoint\.Publish<\w+>` <br> `await.*Publish<\w+>\(` <br> `ConsumerDefinition<\w+>` | `class \w+ : IConsumer<\w+>` <br> `IConsumer<\w+>\.Consume` | Endpoint config: `endpoint\.ConfigureConsumer<\w+>` <br> Type name as fallback |
| EasyNetQ | `IBus\.PubSub\.Publish` <br> `bus\.PubSub\.PublishAsync` | `IBus\.PubSub\.Subscribe<\w+>` <br> `bus\.PubSub\.SubscribeAsync` | First string-literal arg, OR `subscriptionId` parameter |
| RawRabbitMQ.Client | `IModel\.BasicPublish\(` <br> `channel\.BasicPublish\(` | `IModel\.BasicConsume\(` <br> `channel\.BasicConsume\(` | First string-literal arg, OR `[Queue\("<name>"\)]` attribute on class |
| Generic (any) | — | — | `const string QueueName = "<name>"` <br> `RabbitMqOptions\.QueueName = "<name>"` |

Plus patterns from `messaging.extra_attribute_patterns` in projects.yaml.

### Queue name extraction (per match)

```
Order of preference (first hit wins):
  1. String literal in call: BasicPublish("SYNC_GEO_INFO_JOB", ...)
  2. [Queue("...")] attribute on the class containing the call
  3. const string QueueName = "..." in same class
  4. RabbitMqOptions binding in startup (Configure<RabbitMqOptions>(...))
  5. Variable reference — TRACE back one level (single-file scope only)
  6. Cannot resolve → log to dynamic_queue_names with file:line + reason
```

Do NOT attempt cross-file variable tracing — it's high-risk and slow. Log dynamic names instead.

### Consumer attribute extraction (when found)

```
ack_mode:
  - [Consumer(AckMode = AckMode.Manual)] → "manual"
  - [Consumer(AckMode = AckMode.Auto)] → "auto"
  - services.Configure<RabbitMqOptions>(o => o.AutoAck = true) → "auto"
  - No marker → "default-by-lib" (MassTransit defaults to manual; EasyNetQ defaults to auto)

prefetch:
  - PrefetchCount = <N> → N (int)
  - services.Configure(o => o.PrefetchCount = <N>) → N
  - No marker → "default-by-lib" (annotate with lib's default in comment)

concurrent:
  - ConcurrentConsumers = <N>, .Concurrency(<N>) → N

retry_policy:
  - Polly Policy.Handle<X>().Retry(N) near consumer → "retry N times"
  - Polly Policy.Handle<X>().WaitAndRetry(...) → "wait and retry with backoff"
  - try/catch + manual re-publish on serialization error → "manual republish on <type>, no backoff"
  - No marker → null
```

### topology.yaml schema

```yaml
# Auto-generated by scan-init v2.x.x — topology sub-command
# Last updated: <ISO>
# Project: <name>
# Infra mode: full | partial | none
# Brokers: [<from messaging.brokers>]
# Total queues: <int>
# Total high-severity health_flags: <int>

queues:
  SYNC_GEO_INFO_JOB:
    broker: rabbitmq

    published_by:
      - repo: acme-api-task
        class: SyncGeoPassiveEndpointJob
        location: src/Jobs/SyncGeoPassiveEndpointJob.cs:42
        publish_method: BatchPublishAsync
        attributes:
          confirm_mode: not_set         # not_set | required | optional
          mandatory: false

    consumed_by:
      - repo: acme-api-task
        class: SyncGeoInfoJobQueueFlow
        location: src/Consumers/SyncGeoInfoJobQueueFlow.cs:18
        attributes:
          ack_mode: auto                # manual | auto | default-by-lib
          prefetch: 50                  # int or "default-by-lib"
          concurrent: 4                 # int or null
          retry_policy: "retry on 40001, no backoff"

    declared_in:                        # populated only if infra_mode != "none"
      - repo: acme-infra-helm
        path: charts/rabbitmq/values.yaml
        line: 47
        durability: false
        ttl: null
        dlx: not_configured
        max_length: null
        x_message_ttl: null
        auto_delete: false

    related_dashboards:                 # populated only if dashboards repo set
      - repo: acme-grafana
        path: dashboards/rabbitmq-overview.json
        panels_referencing: ["SYNC_GEO_INFO_JOB depth", "consumer ack rate"]

    cross_links:                        # populated only if incidents.yaml exists
      incidents: [PROJ-2017, PROJ-2009]   # tickets mentioning this queue
      heuristics: []                          # populated when heuristics/ files land later

    health_flags:
      - id: hf-001
        severity: high
        type: queue_not_durable
        detail: "durability=false in Helm; messages lost on broker restart"
        linked_concern: c-101            # mirrored in topology/_concerns.yaml
      - id: hf-002
        severity: medium
        type: ack_mode_auto
        detail: "consumer in auto-ack; combined with prefetch=50 this is fragile"
        linked_concern: c-102

publishers_index:                       # class name → queues list (fast lookup)
  SyncGeoPassiveEndpointJob: [SYNC_GEO_INFO_JOB]
  TaskCreatedEventPublisher: [TASK_CREATED, ...]

consumers_index:                        # class name → queues list (fast lookup)
  SyncGeoInfoJobQueueFlow: [SYNC_GEO_INFO_JOB]

orphans:
  declared_no_publisher: [LEGACY_QUEUE_NAME, ...]   # in infra but no code publisher
  declared_no_consumer: [...]                       # in infra but no code consumer
  code_no_infra:                                    # code publishes but not declared
    - class: FooPublisher
      queue: BAR_QUEUE
      location: <repo>/<file>:<line>

dynamic_queue_names:                    # could not statically resolve queue name
  - file: src/Workers/DynamicWorker.cs
    line: 47
    expression: "$\"sync_{type}\""
    reason: "interpolated string with runtime variable"
```

### Health flag rules

Apply per queue after Phase 3. Flag structure: `{ id, severity, type, detail, linked_concern? }`.

| Rule | Condition | Default severity | Bump rule |
|---|---|---|---|
| `queue_not_durable` | `declared_in.durability == false` | high | — |
| `ack_mode_auto_high_prefetch` | `ack_mode == auto AND prefetch > 10` | high | — |
| `ack_mode_auto` | `ack_mode == auto AND prefetch <= 10` | medium | — |
| `no_dlx` | `dlx == not_configured` | low | bump to medium if `recurrence_risk: high` incident cross-linked |
| `retry_no_backoff` | `retry_policy` text contains "retry" but not "backoff/exponential/wait" | medium | — |
| `confirm_mode_not_set` | publisher `confirm_mode == not_set` | medium | — |
| `orphan_queue_no_consumer` | queue in orphans.declared_no_consumer | medium | — |
| `orphan_queue_no_publisher` | queue in orphans.declared_no_publisher | medium | — |
| `code_no_infra` | queue in orphans.code_no_infra AND infra_mode != "none" | high | — (suggests deploy/declaration is missing) |
| `dynamic_queue_name` | queue name in dynamic_queue_names | medium | — |
| `incident_validated` | queue has ≥1 incident cross-link in cross_links.incidents | (modifier — bumps other flags) | bumps medium → high on the same queue's other flags |

### Cross-link bump rule (incidents → topology)

If queue has ≥1 incident in `cross_links.incidents` AND that incident has `recurrence_risk: high`:
- Bump any `medium` health_flag on the same queue → `high`
- Add a `linked_concern` entry of type=risk in topology/_concerns.yaml that mentions the incident IDs

This is how incidents.yaml feeds back into topology severity.

### Fingerprint

```
fingerprint = sha256(
  sorted(<repo>/<rel-path>|<git blob sha> for *.cs files in repos>)
  + sorted(<repo>/<rel-path>|<git blob sha> for files in infra_repos if non-null>)
  + (incidents.yaml.fingerprint if exists else "")
)
```

Format: `sha256:<64-hex>`. The trailing dependency on incidents fingerprint is intentional — when incidents update, topology cross_links should recompute.

### topology/_concerns.yaml entries

Use the standard schema (`_shared/agent-docs-layout.md`). For each `high`-severity health_flag, create a mirrored `type: risk` concern with `linked_health_flag: <id>` back-reference. Pattern concerns (≥3 queues share the same flag type) also go here as `type: concern`.

**Template — high-severity health flag mirror**:
```yaml
- id: c-<n>
  type: risk
  location: topology.yaml#queues.<name>
  description: "<flag.detail>"
  severity: high
  confidence: confirmed
  status: open
  linked_health_flag: hf-<id>
  related_incidents: [<from cross_links.incidents>]
```

**Template — pattern concern (e.g. ≥3 queues with auto-ack)**:
```yaml
- id: c-<n>
  type: concern
  location: topology.yaml
  description: "<N> queues use auto-ack; project lacks consistent ack-mode policy"
  severity: medium
  confidence: likely
  status: open
  related_queues: [<names>]
```

### scan_state.json structure

```json
{
  "status": "in_progress",
  "started_at": "<ISO>",
  "infra_mode": "full | partial | none",
  "last_phase": "phase_1_app | phase_2_infra | phase_3_crosslink | phase_4_health | phase_5_incidents | done",
  "repos_completed": ["api_task", "api_portal"],
  "repos_pending": ["frontend"],
  "queue_count": 0,
  "dynamic_queue_names": [],
  "extraction_errors": []
}
```

### Edge cases & decisions

| Case | Handling |
|---|---|
| `messaging:` block missing | Error + exit (no silent fallback) |
| `messaging.brokers` is empty | Error + exit ("which broker to scan for?") |
| All `infra_repos` null OR block missing | Run in app-only mode; log warning; mark `infra_coverage: none` |
| One of 4 `infra_repos` set (e.g. helm only) | `infra_coverage: partial`; run helm scan, skip rest |
| Repo folder doesn't exist on disk | Log to `extraction_errors`; skip; continue with other repos |
| Queue name uses string interpolation | Log to `dynamic_queue_names`; flag with `dynamic_queue_name` health flag |
| Multiple consumers of same queue (load-balanced) | List all under `consumed_by[]` — this is fine |
| MassTransit auto-generated queue names (endpointNameFormatter) | Log convention to `naming_conventions:` section in topology.yaml; mark explicit naming as out-of-scope |
| Helm chart uses heavy templating | Read raw values.yaml; log uncertainty in `declared_in.notes` if values appear placeholder-like |
| Cross-broker bridge (RabbitMQ→Kafka) | Out of scope v1; log to `unsupported_patterns:` section |
| `incidents.yaml` exists but is empty | Skip Phase 5 silently — no cross-links possible |
| Queue declared in 2 different infra repos with conflicting config | List both `declared_in` entries; emit `conflicting_declaration` health flag with severity=high |

### What scan-init topology must NEVER do

- Run without `messaging:` block (would produce empty output silently)
- Try cross-file variable tracing for queue names (high error rate; log as dynamic instead)
- Modify code or infra files (read-only scan)
- Skip Phase 5 if incidents.yaml exists — the cross-links are the highest-value output
- Default to "infra_coverage: full" when infra_repos has nulls — accuracy matters for downstream skills
