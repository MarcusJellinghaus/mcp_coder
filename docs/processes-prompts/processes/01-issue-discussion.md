# Issue Discussion

Turn a raw idea into a refined, approved issue. This is an interactive stage: you decide scope and requirements.

## Labels

| Label | Category |
|---|---|
| `status-01:created` | human_action |
| `status-01b:analysed-awaiting-blocker` | human_action |
| `status-02:awaiting-planning` | bot_pickup |

`status-01:created` → `status-02:awaiting-planning` (or → `status-01b:analysed-awaiting-blocker` with an open native blocker; 01b → 02 after re-analysis)

Only an open native "blocked by" link parks an issue at `status-01b`. Ignore labels (`blocked`, `wait`, …) don't park: approval still sets `status-02`. `Epic` and `Overview` refuse approval: their status label is ignored.

Restarting an existing `status-01b` session only fetches (no pull). If the issue was re-blocked after the session launched, a later re-analysis may run on a checkout without the merged blocker — rare and accepted.

A major restart from a later stage lands back on `status-01:created` (`mcp-coder gh-tool set-status status-01:created`).

## Actor

Tier: interactive LLM session — you, or a supervisor skill.

- vscodeclaude auto-launches `/issue_analyse`, then `/discuss` (from `labels.json`). It only does so for issues assigned to you, so assign the issue to yourself first.
- `/issue_analyse_supervisor` runs the analysis through the `issue-analyst` agent and approves (→ `status-02:awaiting-planning`, or `status-01b` with an open native blocker) through the `issue-approver` agent (`github_issue_set_status`). It escalates scope and requirements questions to you.

## Slash commands

| Command | Purpose | Resulting label |
|---|---|---|
| [`/issue_analyse`](../../../.claude/skills/issue_analyse/SKILL.md) | Fetch the issue and analyse requirements and feasibility | — |
| [`/issue_requirements`](../../../.claude/skills/issue_requirements/SKILL.md) | Summarise decided items and list the open requirements questions | — |
| [`/discuss`](../../../.claude/skills/discuss/SKILL.md) | Step-by-step discussion, one question at a time | — |
| [`/issue_update`](../../../.claude/skills/issue_update/SKILL.md) | Update the issue on GitHub, preserving the original content | — |
| [`/issue_create`](../../../.claude/skills/issue_create/SKILL.md) | Create a GitHub issue from the discussion | `status-01:created` |
| [`/issue_approve`](../../../.claude/skills/issue_approve/SKILL.md) | Approve the issue | `status-02:awaiting-planning`, or `status-01b` with an open native blocker |
| [`/issue_analyse_supervisor`](../../../.claude/skills/issue_analyse_supervisor/SKILL.md) | Run the analysis through the `issue-analyst` agent, then approve through the `issue-approver` agent | `status-02:awaiting-planning`, or `status-01b` with an open native blocker |

## Failure exits

None — human stage.
