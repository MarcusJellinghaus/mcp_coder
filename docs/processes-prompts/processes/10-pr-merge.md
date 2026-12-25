# PR Merge

A human reviews the pull request, checks CI and merges it.

## Labels

| Label | Category |
|---|---|
| `status-10:pr-created` | human_action |

`status-10:pr-created` → merged and closed. GitHub closes the linked issue automatically, but only for a merge into the default branch. For a non-default base (e.g. an epic branch), mcp-coder's merges (auto-merge, the hub's Merge actions, `merge-pr`) close the issue and comment on it; after a merge with GitHub's own merge button, close it by hand.

## Actor

Tier: GitHub UI — the only strictly human step, unless [`auto_merge`](../../configuration/config.md#auto-merge) is on. Then `create-pr`, `fix-ci` and `fix-conflict` squash-merge after a real green and set `status-99:merged` (or `status-99f:merge-failed`). Open code-scanning alerts and a failed alert check block the merge; a PR blocked by alerts needs a manual merge or a `merge-pr` run after triage, unless a later `fix-conflict` or `fix-ci` run merges it. When merging is on for the run ([`[epic_run] merge`](../../configuration/config.md#epic_run): `on`, or `ask` answered `on`), `/epic_run` merges through [`gh-tool merge-pr`](../../cli-reference.md#gh-tool-merge-pr), independent of `auto_merge`; it also refuses a draft and any mergeable state but clean, and `/epic_run` then sets `status-99:merged`. The hub's Merge action merges a green PR the same way, without a rebase. `status-99` matters for PRs into a non-default base, where GitHub does not close the issue. `status-10:pr-created` has no auto-launched command.

**One merge check.** The bot (`auto_merge`), the hub's Merge action and `merge-pr` run the same check before the squash merge: real-green CI on the head SHA, the code-scanning alert gate, the review state and the head SHA. The review rule: an unresolved review thread or a standing changes-requested review, by any author (the bot included), blocks the merge, and so does a review state that cannot be read. The bot then leaves the issue on `status-10` (an unreadable review state also posts a comment and exits 1); the hub shows `open review threads — not merged`, `changes requested — not merged` or `review state could not be read: … — not merged`; `merge-pr` refuses `threads`, `changes-requested` or `review-read-failed`. There is no force option: resolve the thread, dismiss the review, or merge on GitHub.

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
