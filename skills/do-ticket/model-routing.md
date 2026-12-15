# Model routing — which model and effort for each part of a ticket

The main session runs on **Claude Opus 5.5 at effort `high`**. A few places earn more; some side work earns less.
If you are on a subscription plan, the costs that count are waiting time and plan usage rather than dollars.

Models (API prices per 1M tokens in / out, for scale only):
Claude Fable 5.2 `fable` $8 / $40 (most capable, long turns) · Claude Opus 5.5 `opus` $4 / $20 (default) ·
Claude Sonnet 5.5 `sonnet` $2 / $10 (fast, everyday work) · Claude Haiku 5.5 `haiku` $0.10 / $0.50 (simple, fastest).
Effort: `low` < `medium` < `high` < `xhigh` < `max`. Coding and long agentic work gain from more effort; `max` only
when being right matters more than any time or token cost.

## The map

| Part / job | Model · effort | Why |
|---|---|---|
| **Design session** — 5 requirements … 9.8 (analyze, 6d/6e, test-cases, blast-radius, plan, triage) | **Opus · `xhigh`** | one wrong reading here (a rule, a missed caller) costs the whole ticket; the best place to spend |
| **Build + verify sessions** — 10 … 17 | **Opus · `high`** | coding and testing to a written plan |
| **Stuck debug** — the same test red twice for one cause (before G8 / FM-3X-SAME-ROOT) | subagent **`fable` · `high`**: find the cause only, report back; the main session fixes | a hard problem; cheaper than a third guess |
| **Blind tester pass 2** (`no-manual-qc.md` § B) — reads the ticket + diff | subagent **`fable` · `high`** | another model has other blind spots, so the second test list is truly independent — this is the QC stand-in |
| 13.5 code-quality-review, push-code review | Opus · `high`; **`xhigh`** when the diff touches shared code (a shared library other services consume) or a migration | a miss here reaches PROD |
| Reading-heavy, low-judgement subagents: jira-to-requirements fetch, rendering a spec or report into a fixed template, end-of-ticket report draft, PR description, CI / Sonar log reading, caller sweeps (grep) for blast radius | subagent **`sonnet`** (effort `medium` where the skill sets effort) | reading and filling a known shape |
| The PO-reader check (`_shared/po-questions-protocol.md` § 3) | subagent **`sonnet` · `medium`** | it plays a non-technical reader; depth is not the point |
| Locate a file, count rows, check a status | **`haiku`** (or the Explore agent) | fast; never for a judgement |

## How to apply it

- **Main session model / effort is set at session start, not mid-session.** A model or effort change inside a
  session drops the prompt cache. do-ticket already ends sessions at S1 (after design) and S2 (after push) — the
  SESSION END print names the model and effort for the **next** session from this map (e.g. "next: build session —
  Opus 5.5 · high"). The owner picks it when opening the session. Do not change the running session's model or
  effort yourself.
- **Subagents:** pass `model:` on the Agent call as the map says. This file is the skill instruction that allows a
  subagent on `fable` (a costlier model than the session's) — only in the two rows that name it. Set a subagent's
  `effort` only where a row names one.
- **Unattended** runs follow the same map.
- **Record it:** each `run-telemetry.yaml` phase entry gets `model` and `effort`; each subagent use gets a
  `subagents[]` row `{job, model, effort}`. `_shared/tools/trial_metrics.py` gives the token and time side.
- **Judge by cost per finished ticket, not per call.** A cheaper step that causes another fix round is not cheaper.
  After about 3 tickets on this map, compare with the earlier tickets (trial logs, telemetry) and adjust a row only
  on measured evidence. This map is a **starting point**.
