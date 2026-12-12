# PR Merge

A human reviews the pull request, checks CI and merges it.

## Labels

| Label | Category |
|---|---|
| `status-10:pr-created` | human_action |

`status-10:pr-created` → merged and closed. GitHub closes the linked issue automatically.

## Actor

Tier: GitHub UI — the only strictly human step, unless [`auto_merge`](../../configuration/config.md#auto-merge) is on. Then `create-pr`, `fix-ci` and `fix-conflict` squash-merge after a real green and set `status-99:merged` (or `status-99f:merge-failed`). Open code-scanning alerts and a failed alert check block the merge; a PR blocked by alerts needs a manual merge or a `merge-pr` run after triage, unless a later `fix-conflict` or `fix-ci` run merges it. When merging is on for the run ([`[epic_run] merge`](../../configuration/config.md#epic_run): `on`, or `ask` answered `on`), `/epic_run` merges through [`gh-tool merge-pr`](../../cli-reference.md#gh-tool-merge-pr), independent of `auto_merge`: the same real-green, alert and SHA guards, and it also refuses on unresolved threads, changes requested, a draft and any mergeable state but clean; `/epic_run` then sets `status-99:merged`. `status-99` matters for PRs into a non-default base, where GitHub does not close the issue. `status-10:pr-created` has no auto-launched command.

While the PR waits, see [PR follow-up](71-pr-follow-up.md).

**Tools:** GitHub UI (the PR page)

**Key steps:**

- Final review of changes
- CI green
- Merge

Major rework: add tasks and set `status-05:plan-ready`.

## Slash commands

| Command | Purpose | Resulting label |
|---|---|---|
| [`/check_branch_status`](../../../.claude/skills/check_branch_status/SKILL.md) | Optional pre-merge check of CI, rebase need, tasks and labels | — |

## Failure exits

None — human stage. Conflicts, CI failures, code-scanning alerts and review comments while waiting are handled by PR follow-up.
