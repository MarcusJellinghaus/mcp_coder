# Summary — #1642 issue_analyse_supervisor: blocks-planning report, defaults per question, one-pass rounds, 01b re-analysis, analysis check list

## Goal

Write down what made most final analysis rounds of the #1561 run converge in one pass:
analyst → supervisor decides → one updater → approval. This is prompt text only, on top of
#1558 (merged: scope guard, scoped follow-up round, supervisor-added facts, updater re-check).
#1190 (open) is not a dependency; its shared loop rules stay out of scope.

## Architectural / design changes

No source code, no new modules, no new machinery. The changes form a producer → consumer
contract between three agents and one supervisor skill:

| Producer | New output | Consumer (supervisor step) |
|---|---|---|
| `issue-analyst` report | "Blocks planning" section first; every finding tagged factual fix / design question / constraint; every design question has a recommended default with a reason | Step 2 collects findings in that shape; step 3 takes KISS / existing-structure defaults autonomously |
| `issue-updater` report | "Differs from your brief" heading | Step 5 logs it on `**Updater deviations**:`; step 6 loops on a decision-changing deviation |
| `issue_analyse` "Focus on" | Three checks (own-run dependency, timing assertions, sibling code → native blocker) | Findings flow through the existing report sections |

Supervisor design changes (`issue_analyse_supervisor/SKILL.md`):

- **Autonomous defaults** — a design question with a KISS / existing-structure default that
  changes neither scope nor requirements is decided by the supervisor. The rule is written once
  (step 3). The Role bullets, the triage table and the closing "Escalation" paragraph point to it
  and do not copy it.
- **One-pass rule** (step 6) — replaces "changed in a way that matters". A round of fixes,
  constraints and taken defaults ends the loop. Four triggers loop again: a differing user answer,
  a scope change, a decision-changing updater deviation, an open unmeasured runtime question
  (#1558's trigger, kept).
- **Check before approval** (step 8) — one `github_issue_view` before every `issue-approver`
  launch covers both the brief's decisions / surviving sections and the user-added native blocker
  link. The step 3 escalation of a missing blocker reuses the existing "dependency introductions"
  item.
- **Re-analysis at `status-01b`** (step 8) — extends the existing re-analysis bullet. The start
  check reuses the `Blocked by:` line from Setup step 2 and `issue_approve` step 3's reading rules
  instead of restating them.
- **Log format** — one new line `**Updater deviations**:` after `**Issue updated**:`. Taken
  defaults go on the existing `**Triage**` line.

KISS choices: each rule lives in one place; the analyst's Verdict says "every section before it"
instead of a numeric range; the `01b` rule lives in step 8, with only a one-clause pointer in
Setup step 2 so the start check runs before the round-1 analyst launch; no frontmatter or docs
changes.

## Constraints

- **Deploy-neutral:** `mcp-coder init` deploys `.claude/skills/`, `.claude/agents/` and
  `.claude/knowledge_base/` to other repos.
  - `tests/cli/commands/test_init_deployed_neutral.py` rejects tool and language names in the body
    text: "python", "pytest", "mypy", "ruff", "tach", `.py` file names and so on (its `TERMS`
    list). "coverage", "parallel workers" and "CI" are fine.
  - `tests/cli/commands/test_init_deployed_paths.py` rejects backticked `docs/…` / `tools/…` paths
    unless "in the mcp-coder repository" is on the same line.
  - So the new text names no `.py` files, no `_is_issue_eligible`, no `park.py` and no evidence
    examples (PySide6, `test_scale`, Jenkins). It says "CI or build executors".
- No test pins report sections, log lines or "Focus on" wording. Do not add one: wording tests
  would freeze prompt text. The two deploy tests are the guard.
- Keep #1558's merged text: the core intent, the in-scope / adjacent classification, the scoped
  follow-up round, supervisor-added facts, the unmeasured-runtime trigger and the updater-failure
  stop.

## Files

Created (planning only): `pr_info/steps/summary.md`, `pr_info/steps/step_1.md`,
`pr_info/steps/step_2.md`.

Modified:

| File | Step | Change |
|---|---|---|
| `.claude/agents/issue-analyst.md` | 1 | "Report" section: new order, tags, defaults, Verdict wording |
| `.claude/agents/issue-updater.md` | 1 | "Report" bullet: "Differs from your brief" |
| `.claude/skills/issue_analyse/SKILL.md` | 1 | "Focus on": three checks |
| `.claude/skills/issue_analyse_supervisor/SKILL.md` | 2 | Setup step 2 pointer, Role, steps 2, 3, 5, 6, 8, triage table, Escalation paragraph, log format |

No Python modules, tests, docs or frontmatter change.

## Steps

1. Producer side: analyst report, updater report, `issue_analyse` check list.
2. Consumer side: supervisor skill.
