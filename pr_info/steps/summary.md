# Summary — #1814 feat(hub): Update branch (merge main in) for status-10 PRs that are behind

## Goal

A status-10 PR that is **behind** its base has no fix in the hub today: Merge is not
offered (`merge_ready` excludes `behind`), and its Next Action reads `waiting for merge`
forever. This change adds:

1. A row action **"Update branch (merge main in)"** on behind status-10 issue rows and on
   behind same-repo, non-dependabot PR rows. It calls
   `PullRequestManager.update_branch(n, expected_head_sha=...)` (REST
   `PUT /pulls/{n}/update-branch`, merges the base into the branch).
2. A Next Action `behind base — update branch` (attention red, reason `PR #N: behind base`)
   for behind status-10 issue rows.
3. Requirement lines in `docs/hub/requirements.md` (R-43, R-50).

GitHub's "Update with rebase" is deliberately not offered (it force-rewrites the branch).

## Architectural / design changes

- **New row action module** `hub/core/actions/update_branch.py`, one `Action`
  (`UPDATE_BRANCH`, id `update_branch`, order 77), same shape as `merge.py` / `dependabot.py`:
  - `applies` reads the row only. One function, branching on `row.kind`:
    - common: PR cell present, `mergeable_state == "behind"`, `number` and `head_sha` set,
      `pr_health` not stale;
    - issue rows: status `pr_created`, not held, `escalation_target is None`, session cell
      present with `no_launch` false (as `hand_to_bot._applies`);
    - PR rows: `PR_SAME_REPO is True`, `PR_NO_LAUNCH is False`, author not `dependabot[bot]`
      (case-insensitive; reuses `DEPENDABOT_LOGIN` and `PR_AUTHOR`).
  - `run` makes one REST call on the **normal** action pool (not `long_running`). No dispatch
    lock (no label is written). No `try`: 401/403/429 / rate limits propagate to
    `ActionRunner._run`, whose `action_error` names the reset time.
  - After `accepted` or `refused` the result carries `refresh={pr_health: False}` and
    `force={pr_health: frozenset({row.key})}` — works for issue-row and PR-row keys (forced
    PR-row keys reach `bypass_prs`). `error` requests no refresh.
  - Registered in `ACTIONS` directly after `START_REVIEW_FOLLOW_UP` (keeps
    `test_registered_after_merge` green). Menu position comes from the list slot, not `order`.
- **Shim**: `UpdateBranchResult` re-exported from `mcp_coder.mcp_workspace_github`
  (import + `__all__`). The installed `mcp_workspace` already provides it.
- **Next Action**: one new branch in `_pr_created_action` (`hub/core/assess/next_action.py`),
  after the escalation-target branches and before `ready to merge` / `waiting for merge`:
  - escalation targets (conflict, failing CI, review) still win (decision 1);
  - behind wins over `waiting for merge (CI running)`;
  - a live session text and the hold text still win (they return before
    `_pr_created_action` is called).
  - PR rows' `pr_next_action` (`hub/core/pr_rows.py`) is unchanged.

No new dependencies, no new layers, no changes to sources, the engine or the PR cell.

## Files

### Created
- `src/mcp_coder/hub/core/actions/update_branch.py` — the `UPDATE_BRANCH` action (step 1)
- `tests/hub/core/actions/test_update_branch.py` — its unit tests (step 1)

### Modified
- `src/mcp_coder/mcp_workspace_github.py` — export `UpdateBranchResult` (step 1)
- `src/mcp_coder/hub/core/actions/__init__.py` — register `UPDATE_BRANCH` (step 1)
- `docs/hub/requirements.md` — R-43 and R-50 lines (step 1)
- `src/mcp_coder/hub/core/assess/next_action.py` — behind branch + module docstring (step 2)
- `tests/hub/core/assess/test_next_action_status.py` — behind Next Action tests (step 2)
- `tests/hub/test_real_data_probe.py` — `"behind base"` in `ALLOWED_NEXT_ACTIONS["awaiting_merge"]` (step 2)

## Steps

1. [step_1.md](./step_1.md) — Update-branch row action (issue and PR rows), shim export, docs.
2. [step_2.md](./step_2.md) — Next Action `behind base — update branch` for status-10 issue rows.
