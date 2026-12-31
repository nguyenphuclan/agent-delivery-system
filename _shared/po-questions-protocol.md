---
name: po-questions-protocol
description: How the agent asks the PO. One Jira comment that tags the PO and holds three groups - Questions (only the PO can answer, max 3), Proposals (no reply = we build it), Decided by the agent (with the reason). A fresh "PO reader" agent checks the draft before the dev approves the post. Urgent must-answer questions carry a red REQUIRED mark. Used by do-ticket and any skill that posts questions or a spec comment to the ticket.
---

# PO questions — one comment, three groups, few questions

The working model: the dev takes a ticket, the agent filters the questions that ONLY the PO can answer,
and posts them in Jira with the PO tagged. What the agent can decide, it decides and says why. What it
suggests, it marks as a suggestion. **Do not ask too many or vague questions — that confuses the PO.**

Who reads this: `do-ticket` (after Phase 6 `analyze`), and any skill of yours that posts questions or a spec
comment to the ticket. One protocol, so the PO sees one shape.

## 1. Sort every open point into one of three groups

Start from every open point: the analyze open questions, requirements marked `Conflict` / `Undefined`, the
`Q-CHOICE`s, business findings of a spec review. First answer what the ticket, the comments, the docs and the
code can answer. Whatever is left goes in ONE group:

| Group | Goes here when | What happens if the PO says nothing |
|---|---|---|
| **Q — Question for the PO** | Only the business can answer it, and a wrong guess costs real rework or harm. Every `gap` (a durable business rule, `do-ticket/promote-knowledge.md` § Question sort) lands here — a gap is never a D. | We build our recommended option and keep going. The answer can still change it (an update cycle in the same ticket). |
| **P — Proposal** | We can pick a good default, but the PO may want something else and would notice the difference. | We build the proposal. |
| **D — Decided by the agent** | The code, the ticket, a comment or a doc settles it, or the choice cannot be seen by users. | Nothing — it is for information. |

**Unsure between Q and P → ask: "would the PO be upset to find out after release?"** Yes → Q. No → P.

### REQUIRED — urgent must-answer (red mark)

A Q is **REQUIRED** only when BOTH hold:
1. A wrong guess cannot be cheaply undone after release: data written to existing records, a value users
   or customers see and act on, a message to another team's system, money, legal, a migration.
2. It blocks the merge or the release date of this ticket.

A REQUIRED Q still does not stop the build: build what does not depend on it, and the recommended option
behind it. It **blocks the push of the final PR / Done** until answered. Most tickets have none. More than
one REQUIRED is a smell — check again whether the code answers one of them.

When a comment holds a REQUIRED Q, tell the owner in chat in the same turn, in one line:
*"Q-n is REQUIRED and urgent — message the PO directly: <the question in one line>."* The owner chases the PO.

## 2. Limits — the PO must be able to answer in about 2 minutes

- **Q: at most 3** open at a time on a ticket (all our comments together). A 4th → merge two, or turn the
  weakest one into a P. Still too many → the ticket is not ready: say so to the owner instead of posting.
- **P: at most 5.** **D: at most 6** lines; more → keep the ones users would notice and end with
  "N smaller choices are listed in the spec, section Clarifications".
- One topic per id. One or two sentences per item, ≤ 25 words each.
- **Every Q** has: a "Today:" sentence (what the system does now), closed options (A / B, at most 3), and
  "We recommend X because …". The PO can answer with "Q4: A".
- **Product words only**: screen names, statuses and fields as users see them. No file paths, class names,
  method names, table names, endpoints, or words like nullable, enum, DTO, migration (say "existing
  orders" instead).
- Numbers: Q continues after the ticket's last `Q-n`. P and D have their own series (P1…, D1…), and keep
  their numbers in later comments.

## 3. The PO-reader check (the "discussion") — before the dev sees the draft

Spawn ONE fresh subagent (Agent tool, `general-purpose`, model `sonnet` — `do-ticket/model-routing.md`). It is the PO. Give it ONLY what the PO has: the
ticket summary + description + the draft comment. **No code, no analysis files, no chat history.**
Prompt shape:

> You are the Product Owner of this ticket. You know the product well but never read code. Read the draft
> comment below. Return JSON: for each Q/P/D id — `clear` (yes/no), `answer_in_1_min` (yes/no, Q only),
> `unclear_words` [], `should_be` ("Q" | "P" | "D" | "drop") with a one-line reason. Then `overall`: is
> anything here a question you would expect the team to decide themselves? Is anything you would want to
> know missing? Be strict: a question you need to think about for more than a minute fails.

Fix every fail, then run the check once more (at most 2 rounds). Still failing after 2 → do not post:
show the owner the text and the open fail, and write it into `po-questions.md`. Record the rounds in `po-questions.md`
(`PO-reader: 2 rounds, 3 fixes`). Skip the check only when the comment has no Q and no P.

## 4. The comment

English (the PO reads English). Jira **ADF** (`contentFormat: "adf"`) — needed for the mention and the red
mark. Mentions: `projects.<active>.po.per_jira_project[<jira project>]`, else `po.default`
(a board in shared ownership lists every owner, and all of them are tagged). One mention per person.

```
@<PO> — <N> question(s) on <KEY> before we finish it. Please reply in a comment, e.g. "Q4: A".
⛔ Blocking: please answer Q4 first — we cannot finish this ticket without it.      ← the ONE red line

Questions for the PO
Q4. REQUIRED  <question>
    Today: <one sentence>.
    A) …   B) …
    We recommend A: <one line why>.
Q5. <question> …

Proposals — if you do not reply, we build it this way
P1. <what we will do> — <one line why>.

Decided by the agent — for your information
D1. <decision> — <reason: the system already does X / the ticket says Y / users cannot see it>.
```

- **The red line**: when the comment holds a REQUIRED Q, the line right under the mention line is **one**
  sentence in red bold — Jira's "Bold red" `#bf2600` (HTML body: `<span style="color: #bf2600"><strong>…</strong></span>`;
  ADF: `strong` + `textColor`) — that names every REQUIRED Q and what waits on it: *"⛔ Blocking: please answer Q4
  first — we cannot finish this ticket without it."* It is the first thing the PO reads, so a busy PO answers the
  blocking one even if they read nothing else. No REQUIRED Q → no red line.
- **REQUIRED in red**: also an ADF text node `"REQUIRED"` (same marks) before each blocking question's text, so
  the PO finds it in the list. The red line and these markers are the only red in the comment.
- A group with no items is left out.
- **No Q → no comment of its own.** P and D go into `spec.md` instead and reach the ticket with the spec comment
  (§ 5). Only a comment that needs the PO's answer tags the PO.
- No positive summary, no account of how we searched, no file paths.

## 5. Merge with the spec comment, or post on its own

If your flow also posts a spec comment on the ticket (a pointer to the published spec), and a spec review
produces business findings, sort those findings into Q / P / D like any other open point.

**First, does the block hold a Q?**

| The block has | Do | Tag the PO? |
|---|---|---|
| **At least one Q** | A comment of its own **now**, after analyze — the blocking questions come first. Its P and D ride in the same comment | **Yes** |
| **No Q — only P and / or D** | **No comment now.** Write each P into `spec.md` `## Clarifications` as `P1 (proposal — PO may object): <what we build> — <why>`, each D the same way (or under Assumptions). When the spec comment is posted, it carries one line: *"Proposals in the spec: P1, P2 — reply here if you disagree."* Record `po_comment.status: in-spec` | **No** |
| Nothing at all | Nothing to write; `po_comment.status: none-needed` with the reason | — |

A P that the PO would surely want to see **before** the build is a Q by § 1's test — treat it as one.

Then, for a block that holds a Q:

| Situation | Do |
|---|---|
| The PO block is ready and the spec comment posts in the same step | **One comment.** PO block first (mentions on the first line), then the spec pointer. Record `po_comment.merged_into: <spec comment id>`. |
| The PO block is ready before the spec is published (the usual case: questions after analyze, spec near the end) | **Post it on its own now.** Do not wait for the spec. The later spec comment carries one line, no new mention: "PO questions: Q4 answered (A), Q5 open — see comment <date>." |
| New Q/P appear later (spec review, testing) while our earlier Q is still unanswered | A new short comment with only the new items (an edited comment does not notify the PO). The limit of 3 open Q counts both comments. |

## 6. Posting, answers, records

- **The dev approves the post.** Show the exact text in chat (after the PO-reader check), post after the
  dev's yes. A Jira write is outward-facing; AI-first does not change that. When nobody is at the machine, write it to
  a local questions file instead and post nothing.
- Record in `ticket-context.yaml` → `po_comment: {status: posted | merged | in-spec | none-needed, id, posted_at, merged_into, items: [{id, group, required,
  recommended, built_with, status: open|answered|dropped, answer, answered_at}]}` and the same list in
  `{ticket_dir}/po-questions.md`.
- **Read answers** at every resume (`do-ticket` Phase 0) and before `commit` (16) and `pr-ready` (21): read
  the ticket comments newer than `po_comment.posted_at`. An answer → K2 knowledge checkpoint (the docs get
  the rule now) + `decisions[]`. An answer that differs from `built_with` → an update cycle in this ticket.
- **No answer** → nothing stops, except an open REQUIRED Q, which blocks the final push / Done. The
  end-of-ticket report (open choices) lists every open Q with what we built in its place.
- A P or D the PO objects to later → treat it like an answered Q.
