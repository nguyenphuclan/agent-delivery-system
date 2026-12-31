# scan-init: conventions

One command of [scan-init](../SKILL.md). Read its part "Common" first: output path, stale check, state file, honesty rules, fingerprint.

## scan-init conventions

Extracts git, CI, and security conventions. Fully automatic.

**source_globs**: `.git/config`, `.github/workflows/*.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, `**/.editorconfig`

**Output**: `public-project-docs/<project>/conventions/`

```
conventions/
  git.yaml            ← branch prefix, commit format, hotfix prefix
  ci.yaml             ← CI provider, workflow paths, PR template location
  security.yaml       ← secret regex patterns, auth endpoint patterns
  conventions_scan_state.json
```

### Extraction logic

**git.yaml** — from `.git/config` + branch name heuristics:
```yaml
branch:
  feature_prefix: ""          # acme uses bare ticket IDs, no prefix
  hotfix_prefix: "hotfix/"
  main_branch: master
  protected_branches: [master, main]
commit:
  format: "conventional"      # detected from recent git log
  scope_required: false
```

**ci.yaml** — from `.github/workflows/` (check each repo directory; consolidate):
```yaml
provider: github-actions
repos:
  acme-api-task:
    workflows:
      - name: build-and-test
        path: acme-api-task/.github/workflows/build.yml
        triggers: [push, pull_request]
        runs_on: ubuntu-latest
  acme-frontend:
    workflows:
      - name: ng-build
        path: acme-frontend/.github/workflows/ng-build.yml
        triggers: [push, pull_request]
        runs_on: ubuntu-latest
pr_template: .github/PULL_REQUEST_TEMPLATE.md    # from any repo that has it
version_bump_strategy: "feat/* branch → minor; PROJ-* → patch"
```

If all repos share the same workflow file (monorepo-style): collapse into a single `workflows:` block without per-repo grouping.

**security.yaml** — regex scan across source files (names only, not content):
```yaml
secret_patterns:
  - regex: "(password|secret|apikey|token)\\s*=\\s*['\"][^'\"]{8,}"
    description: "Hardcoded credential pattern"
auth_endpoints:
  - pattern: "/api/auth/*"
  - pattern: "/connect/token"
```
