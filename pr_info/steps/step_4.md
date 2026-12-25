# Step 4 — Merged-PR lookup and merged end

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Write the tests first, then the code. One commit.

Precondition: `PullRequestManager.find_merged_pr_by_head_sha` exists in the installed
`mcp_workspace` and is reachable through `mcp_coder.mcp_workspace_github.PullRequestManager`. If
it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/steps.py`
- `src/mcp_coder/workflows/fix_conflict/core.py`

## WHAT

- `steps.py`:
  - `find_merged_pr(project_dir: Path, branch: str, shas: Sequence[str | None]) -> int | None`
    — the number of a merged PR whose head is one of `shas` or `origin/<branch>`; None when none
    is found or every lookup failed.
  - `merge_verdict(run, branch, outcome, shas: Sequence[str | None], retry: bool = False) -> tuple[str | None, str | None, int | None]`
    — when `state is None`, calls `find_merged_pr` inside the phase; a found PR gives verdict
    `None` (phase ok). Returns `(state, verdict, merged_pr)`.
  - `end_as_merged(run: RunContext, branch: str, pr_number: int) -> int` — terminal outcome step.
  - `head_sha(run: RunContext) -> str | None` — the full SHA of HEAD, or None; wraps
    `get_latest_commit_sha(run.project_dir)`. A workflow script must not call git itself
    (`workflow_scripts` import-linter contract), so `core.py` reads HEAD through this step.
- `core.py`:
  - `shas = [head_sha(run)]` before round 1; append `head_sha(run)` after each
    `rebase_onto_base`.
  - after the verdict(s): `if merged_pr: return end_as_merged(run, branch, merged_pr)` before
    `if verdict: raise ...`. This applies after either round and for any outcome (also
    `push_failed`).
  - Update the docstrings (`fix_conflict`, `run_fix_conflict_workflow` exit codes).

## HOW

- `steps.py` imports `PullRequestManager` from `mcp_coder.mcp_workspace_github`,
  `get_remote_branch_commit_sha` from `mcp_coder.mcp_workspace_git`, `apply_final_label` from
  `mcp_coder.workflow_utils.label_transitions`, `manager_kwargs` from
  `mcp_coder.workflow_utils.github_target`, `raise_if_rate_limited` from
  `mcp_coder.workflow_utils.rate_limit` (a rate limit is not swallowed by the per-SHA
  `except`, as in the label code).
- `steps.py` also imports `get_latest_commit_sha` from `mcp_coder.mcp_workspace_git` (full SHA or
  None, never raises) for `head_sha`.
- `core.py` imports `head_sha` and `end_as_merged` from `.steps`; it imports nothing from
  `mcp_coder.mcp_workspace_git` (forbidden by the `workflow_scripts` contract in `.importlinter`).
- `PullRequestManager(**manager_kwargs(project_dir))`, as `poll_mergeable_state` does.

## ALGORITHM

```
find_merged_pr:
  candidates = dict.fromkeys(s for s in [*shas, get_remote_branch_commit_sha(project_dir, branch)] if s)
  for sha in candidates:
      try: number = PullRequestManager(**manager_kwargs(project_dir)).find_merged_pr_by_head_sha(sha)
      except Exception as exc:
          raise_if_rate_limited(exc)
          logger.warning("Merged-PR lookup failed for %s: %s", sha[:7], exc); continue
      if number: return number
  return None

end_as_merged:
  logger.log(OUTPUT, "Fix conflict: PR #%d is already merged", pr_number)
  issue = extract_issue_number_from_branch(branch)
  if issue is None: logger.warning("No issue number in branch %s - merged label skipped", branch); return 0
  if not run.update_issue_labels: return 0
  return apply_final_label(run.project_dir, run.definition.busy_label_id, "merged", issue)
```

## DATA

- `merge_verdict -> (state, verdict, merged_pr)`; `merged_pr` is set only when `state is None`.
- `end_as_merged -> 0`, or `apply_final_label`'s exit code (1 after its retry).

## TESTS

- `tests/workflows/fix_conflict/test_core.py` — extend `_patched`: patch
  `f"{STEPS}.PullRequestManager"` (mock with `find_merged_pr_by_head_sha.return_value = None` by
  default), `f"{STEPS}.get_remote_branch_commit_sha"`, `f"{STEPS}.apply_final_label"` and
  `f"{STEPS}.get_latest_commit_sha"` (full 40-char SHAs; read by `head_sha`). Cases:
  - no open PR, merged PR found → `apply_final_label(PROJECT_DIR, "fixing_merge_conflict", "merged", 123)`
    with the explicit number, exit 0, no failure handling, no runtime success label, no
    auto-merge (with `auto_merge=True`: `run_auto_merge` not called);
  - same with a `push_failed` outcome → merged, exit 0;
  - merged PR found only by `origin/<branch>` SHA, and only by the pre-rebase SHA;
  - round 1 `dirty`, round 2 no open PR, merged PR found by the round-2 HEAD;
  - merged PR found, branch without issue number → warning, no label, exit 0;
  - lookup raises for one SHA, another SHA finds the PR → merged;
  - lookup raises for all SHAs, or finds nothing → status-74 "no open PR found for branch" as
    today;
  - no SHA available (all None) → `find_merged_pr_by_head_sha` not called, status-74;
  - `apply_final_label` returns 1 → exit 1.
- `tests/workflows/fix_conflict/test_steps.py`:
  - `test_merge_verdict_phase` (line 80) changes for the new required `shas` argument and the
    3-value return: `merge_verdict(_run(), BRANCH, _OK, [SHA]) == (state, verdict, None)`;
    new case: `state None` + merged PR found → `(None, None, 7)`, phase `ok`;
  - `find_merged_pr`: deduplicates SHAs and skips None; adds `origin/<branch>`; first hit wins;
    a raising lookup is skipped with a warning; a rate-limit error propagates; no SHA → no
    `PullRequestManager` call;
  - `end_as_merged`: issue number from the branch → `apply_final_label(PROJECT_DIR, "fixing_merge_conflict", "merged", 123)`
    and its exit code returned; branch without number → warning, no label, 0;
    `update_issue_labels=False` → no label, 0;
  - `head_sha`: returns `get_latest_commit_sha(run.project_dir)` (full SHA, and None passed
    through).
- `tests/workflows/fix_conflict/test_phase_lines.py`: no open PR + merged found →
  `merge_verdict` ends `ok`.
- `tests/workflows/fix_conflict/test_output_lines.py`: keep green; add patches only if a no-PR
  path now reaches GitHub.
- Integration tests: none.
