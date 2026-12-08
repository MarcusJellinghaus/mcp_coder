# Summary — #1582 Hub: Merge button on a green, mergeable PR

Part of epic #1561 (step F9). Read the issue first; this summary and the step
files implement it.

## Goal

A row whose PR is green and mergeable gets one inline action, **Merge**. One
click (after a confirmation) squash-merges the PR with the same guards as the
bot's auto-merge (head SHA guard, code-scanning alert gate) and moves the issue
to `status-99:merged`, visible at once through a cache patch.

## Architectural / design changes

1. **Checkout-free merge chain (`target` argument).** The functions the hub path
   uses take one `target: Path | str` first argument — a project directory
   (bot, unchanged) or a repo URL (hub). A new helper
   `workflow_utils/github_target.manager_kwargs(target) -> ManagerKwargs`
   (a `TypedDict(total=False)` with `project_dir: Path` / `repo_url: str`, so
   `**` unpacking type-checks) returns the manager constructor keywords; every
   module still builds its own manager (`PullRequestManager(**manager_kwargs(target))`),
   so existing `patch("…merge.PullRequestManager")` patches stay valid.
   `post_issue_comment` keeps `IssueManager(target)` for a `Path`, whose test
   asserts that positional call.
   Functions changed: `run_auto_merge`, `_pr_head_sha`,
   `_wait_for_code_scanning`, `_check_alert_gate` (merge.py),
   `_poll_mergeable_state` (rebase.py), `apply_final_label`
   (label_transitions.py), `build_failure_comment`, `post_issue_comment`
   (failure_handling.py). Call shapes of existing callers are unchanged.
2. **Repo-URL mode in `run_auto_merge`** (`isinstance(target, str)`), differing
   from the bot path at exactly three places:
   - failed alert check → `pr_created` (bot: `merge_failed` + comment);
   - 409 on the merge call → `pr_created` (bot: `merge_failed` + comment);
   - `dirty` / `behind` after the one read-only `_poll_mergeable_state` →
     `pr_created` with that reason; never a rebase.
   URL mode requires `verified_sha` (`ValueError` otherwise), so it never reads
   a local HEAD. Its `merge_failed` comment fields carry `Branch` (`branch @
   sha7`) and `PR` (`#N`); `build_failure_comment` skips `_branch_head` for a
   URL target.
3. **`MergeOutcome` gains `reason` and `rate_limit_reset`** — additive,
   `field(default=None, compare=False)`, so every existing
   `== MergeOutcome("pr_created")` assertion still holds. `reason` is a fixed
   `MergeReason` Literal: `pr_changed`, `alerts_open`, `alert_check_failed`,
   `rate_limited`, `dirty`, `behind`, `merge_failed`. Set where the outcome is
   built, the same in both modes.
4. **Finish core** `finish_merge_outcome(target, outcome, …) -> tuple[int, bool]`
   returns `(rc, label_written)`; `finish_auto_merge` keeps its signature and
   returns `rc` only.
5. **Hub action `hub/core/actions/merge.py` (`MERGE`)**, registered in
   `ACTIONS`: `inline=True`, `long_running=True`, `busy_label="merging…"`,
   confirm "Squash-merge PR #N into <base>?". `applies` reads only the row
   (status, `PR_CELL`, staleness, hold, `SESSION_CELL.no_launch`); `run`
   re-checks `ctx.options.no_launch`, calls `run_auto_merge(repo_url, …,
   verified_sha=PR_CELL.head_sha)`, runs the finish core only for `merged` /
   `merge_failed`, patches the cache from the **actual** old label in
   `ctx.snapshot.issues[key]["labels"]`, and returns a replacement `IssueData`,
   a `refreshed_at` memory update and `refresh={"pr_health": False}`. Every
   not-merged outcome is `ok=False` with a fixed reason text as `message` (the
   status bar shows it, no UI code). One log line per merge.

No new dependency, no shim export, no UI code change. `tach.toml` already lists
`mcp_coder.workflow_steps` for the hub ("Auto-merge step").

## Files

Created:
- `src/mcp_coder/workflow_utils/github_target.py`
- `src/mcp_coder/hub/core/actions/merge.py`
- `tests/workflow_utils/test_github_target.py`
- `tests/workflow_steps/test_merge_reasons.py`
- `tests/workflow_steps/test_merge_repo_url.py`
- `tests/hub/core/actions/test_merge.py`
- `tests/hub/ui/test_merge_ui.py`

Modified:
- `src/mcp_coder/workflow_steps/merge.py`
- `src/mcp_coder/workflow_steps/rebase.py` (`_poll_mergeable_state` only)
- `src/mcp_coder/workflow_utils/label_transitions.py` (`apply_final_label` only)
- `src/mcp_coder/workflow_utils/failure_handling.py` (`build_failure_comment`, `post_issue_comment`)
- `src/mcp_coder/hub/core/actions/__init__.py` (register `MERGE`)
- `tests/workflow_steps/test_merge_finish.py` (finish-core tests)
- `tests/workflow_utils/test_final_label.py` (URL-target case)
- `tests/workflow_utils/test_failure_handling.py` (URL-target cases)
- `tests/workflow_steps/test_rebase_poll_mergeable.py` (URL-target case)
- `docs/hub/architecture.md`, `docs/hub/open-decisions.md` (D-26), `docs/hub/data-model.md` (§5.2)

Unchanged (must stay green): all callers of `apply_final_label` /
`build_failure_comment` / `run_auto_merge` / `finish_auto_merge` and their tests.

## Steps

1. `github_target` helper + `target` in rebase / label_transitions / failure_handling.
2. `MergeOutcome.reason` + `rate_limit_reset`, set on every outcome (bot path).
3. Finish core `finish_merge_outcome` → `(rc, label_written)`.
4. Repo-URL mode in `merge.py`.
5. Hub `MERGE` action + registration; docs (D-26, architecture, data-model §5.2).
6. `hub_ui_integration` test for the inline button and its confirmation.

## Checks for every step

Run `mcp__mcp-tools-py__run_format_code`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (fast unit-test marker set from CLAUDE.md, `-n auto`), plus
`run_lint_imports_check` and `run_tach_check` when imports changed. All must
pass before the commit. Tests patch `time.sleep`; no wall-clock assertions.
