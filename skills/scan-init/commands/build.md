# scan-init: build

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

## scan-init build

Extracts build, run, and test configuration from project files. Fully automatic.

**source_globs**: `**/*.csproj`, `**/package.json`, `**/launchSettings.json`, `**/docker-compose*.yml`, `**/appsettings*.json`

**Output**: `public-project-docs/<project>/build/`

```
build/
  build.yaml       ← per-repo build command + output dir
  run.yaml         ← services, ports, dependencies
  test.yaml        ← test projects, run commands, base classes
  build_scan_state.json
```

### Multi-repo grouping

Read `projects.yaml → repos` map to resolve which repo each file belongs to. Match each discovered file's path against the repo directory name to assign its `service_key`. Fall back to directory heuristics if `repos` map is absent.

Group `build.yaml` entries by `service_key`. Group `test.yaml` entries by `service_key`. Consolidate `run.yaml` services from all repos into a single `services:` block (docker-compose at `repos_root` level takes priority; per-repo `launchSettings.json` fills gaps).

### Extraction logic

**build.yaml** — from `*.csproj` / `package.json` (grouped by repo):
```yaml
repos:
  acme-api-task:
    stack: dotnet
    build_cmd: "dotnet build src/TaskApi.csproj"
    output_dir: bin/Release/net8.0/
    target_framework: net8.0
  acme-frontend:
    stack: angular
    build_cmd: "npm run build --project=acme-client"
    output_dir: dist/acme-client/
```

**run.yaml** — from `launchSettings.json` + `docker-compose.yml`:
```yaml
services:
  task-api:
    port: 5001
    profile: "TaskApi"
    depends_on: [postgres, redis]
  identity-provider:
    port: 5002
    profile: "IdentityProvider"
    depends_on: [postgres]
```

**test.yaml** — from `*.Tests.csproj` + test class base class detection (flat list, `repo` field for attribution). Skip copies under `bin/`, `obj/`, `dist/`, `node_modules/`. Only projects that hold tests; name a repo without any in the report, not here:
```yaml
test_projects:
  - project: TaskApi.Tests
    repo: acme-api-task
    run_cmd: "dotnet test src/TaskApi.Tests/TaskApi.Tests.csproj"
    base_class: RunTestWithPostgres
    uses_real_db: true
    test_count_approx: 47
  - project: PortalApi.Tests
    repo: acme-api-portal
    run_cmd: "dotnet test src/PortalApi.Tests/PortalApi.Tests.csproj"
    base_class: RunTestWithPostgres
    uses_real_db: true
    test_count_approx: 23
```
