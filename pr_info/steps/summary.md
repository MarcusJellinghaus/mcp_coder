# Summary: close the issue after merging its PR into a non-default branch (#1997)

## Goal

GitHub acts on `Closes #N` only when a PR merges into the default branch. When
mcp-coder merges a PR into another branch (an epic / feature branch named in
`### Base Branch`), it now closes the issues the PR body names with a closing
keyword and comments on each, so the issues they block are released. `/epic_run`
learns to work with such feature branches.

## Architectural / design changes

- **One close point for all merge paths.** `squash_merge` in
  `src/mcp_coder/workflow_steps/merge_check.py` calls a new private helper
  `_close_merged_issues(target, pr)` when the attempt kind is `merged` (this
  includes a 405 reported as merged). The bot's auto-merge, the hub's `MERGE` and
  `MERGE_PR` actions and `gh-tool merge-pr` all call `squash_merge`, so no caller
  changes and no merge path can forget the close.
- **No new module, no new public API.** The helper sits next to `squash_merge`.
  `MergeAttempt` and every caller's outcome mapping stay unchanged.
- **Issue numbers** come from the existing, unchanged `closing_issue_numbers`
  (`workflow_steps/pr_description.py`), applied to the PR body already in hand
  (`pr.get("body") or ""`). No body or no keyword → no GitHub call at all, so
  existing merge tests (their PR dicts carry no body) need no stubs.
- **Default branch** comes from GitHub (`IssueManager.get_default_branch()`),
  never from a checkout: the hub and `merge-pr --repo` have none. Base equal to
  the default branch → nothing happens (behaviour of default-branch merges is
  unchanged; GitHub closes the issue).
- **Per issue, one read decides:** `get_issue_or_raise` gives `state` and the
  web `url`. A `/pull/` url → the number is a PR, skipped (closing it would close
  the PR). `closed` → skipped. Otherwise `close_issue`, verify the returned issue
  (`number == n` and `state == "closed"`; the library returns an empty issue on a
  swallowed error), then `add_comment` (only after a successful close).
- **Never raises.** Manager construction + default-branch lookup sit in one
  `try`, each issue in its own `try`; every exception (incl. 401/403, rate
  limits) becomes a warning. One warning format for every failed close, ending in
  the fixed phrase `close it by hand`, which `/epic_run`'s operator matches. No
  log line starts with `merged PR #` or `refused: ` (merge-pr's stdout contract).
- **`update_issue_labels` / `post_issue_comments` do not gate the close or its
  comment.** The merged label stays with the callers and still works on a closed
  issue (`transition_issue_label` has no open-state check).
- **`/epic_run`:** one new section "Issues with a non-default base" in
  `.claude/skills/epic_run/SKILL.md` holds the new rules (skip the local base
  update, fetch before each analysis round, read `origin/<base>` in every analyst
  launch prompt, failed-close warning handling, merged-but-open hint, end of run);
  the existing sections get one-line pointers. `issue_analyse_supervisor` is not
  changed. The "Merged blocker still open" stop stays as the fallback.

## Files created or modified

Created:
- `tests/workflow_steps/test_merge_close.py`

Modified (code, step 1):
- `src/mcp_coder/workflow_steps/merge_check.py` — helper, call in `squash_merge`, module docstring
- `src/mcp_coder/cli/commands/merge_pr.py` — module docstring, parser description
- `src/mcp_coder/hub/core/actions/merge.py` — module docstring, `_run_pr` docstring
- `vulture_whitelist.py` — remove `_.close_issue`

Modified (docs, step 2):
- `docs/repository-setup/github.md` — Epic Branches, token section, permission table
- `docs/configuration/config.md` — "Auto-merge"
- `docs/processes-prompts/processes/10-pr-merge.md`
- `docs/cli-reference.md` — `gh-tool merge-pr`

Modified (`/epic_run`, step 3):
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`
- `.claude/agents/epic-run-operator.md`

## Steps

1. [step_1.md](./step_1.md) — close helper in `squash_merge` (TDD), docstrings, vulture entry
2. [step_2.md](./step_2.md) — user docs
3. [step_3.md](./step_3.md) — `/epic_run` skill, list mode, operator agent

## Not covered

PRs merged with GitHub's merge button (needs a GitHub Action; close by hand).
`closing_issue_numbers` matches fewer forms than GitHub (`Closes #12, #13` gives
only 12; `owner/repo#12`, URLs and `GH-12` are ignored) — accepted.
