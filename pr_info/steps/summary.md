# Issue #1555 — fix-conflict: retry when main moves, end a merged PR as merged, name check problems

## Goal

`fix-conflict` can resolve the conflicts and still end on `status-74:pr-merge-conflict` with a
wrong or misleading verdict. Three fixes:

1. **Main moved during the run.** Rebase `ok` and pushed, but the PR is `dirty` → run the whole
   rebase once more (git-only, LLM on conflict, checks, push) and judge again. Still `dirty` →
   status-74 as today. At most one retry.
2. **Merged PR.** No open PR at the merge verdict → look up a merged PR by head commit. Found →
   `status-99:merged`, exit 0, no auto-merge.
3. **Check problems.** Checks could not run, or still fail after the LLM's fixes → status-74 stays,
   but Verdict, Reason and log message name the check problem instead of a conflict.

Plus: label description of `status-99:merged` becomes "PR merged", and the docs follow.

## Architectural / design changes

### Rebase engine: a machine-readable check-problem signal

- `RebaseOutcome` (`workflow_steps/rebase/git_only.py`) gets one new field
  `check_problem: CheckProblem | None = None`, with
  `CheckProblem = Literal["could_not_run", "still_failing"]`.
- Where it is set:
  - `check_loop.LoopResult` gets the same field. `verify_and_fix` sets `"still_failing"` on the
    "N unfixed regression(s)" stop. The baseline `CheckRunError` is caught in `verify_and_fix`
    around the `_baseline(...)` call (moved out of `_baseline`), which then returns the unchanged
    stop text "Baseline checks failed to run: ..." with `"could_not_run"`. `_baseline` keeps its
    return type. The other baseline stops (HEAD, tree, reset) stay `None`: git problems.
  - `engine._end` takes a `check_problem` kwarg. `_verify` passes the loop's value; the
    `except CheckRunError` branch of `run_llm_rebase` (verification run or toolkit load) passes
    `"could_not_run"`.
  - `fallback.rebase_with_llm_fallback` carries `check_problem` in its `not result.ok` branch. The
    outcome keeps the git-only `reason` (`conflict` / `rebase_failed`), as today.
- Stop texts, `PLAIN_REASONS` and `comment_reason` are unchanged. The review workflow never reads
  the new field, so it behaves as before.

### fix-conflict: two rounds, merged end, check-problem wording

- `fix_conflict/core.py` runs at most two explicit rounds (no loop):
  round 1 → verdict; if the outcome was `ok` and the state is `dirty` → one log line, round 2 →
  verdict. Comment and end line describe the last round.
- `merge_verdict(run, branch, outcome, shas, retry=False)` (`fix_conflict/steps.py`):
  - calls `phase.fail()` only when a verdict remains and no retry follows → a successful retry
    shows no failed phase;
  - when no open PR is found (`state is None`), looks up a merged PR inside the same phase via
    `find_merged_pr`; a found PR means no verdict;
  - returns `(state, verdict, merged_pr)`.
- `find_merged_pr(project_dir, branch, shas)`: deduplicated full SHAs — HEAD before round 1, HEAD
  after each round (read through the new step `head_sha(run)` in `steps.py`, called from
  `core.py`; it wraps `get_latest_commit_sha`, which returns the full SHA or `None` and never
  raises — the workflow script itself must not import git helpers), and `origin/<branch>` (`get_remote_branch_commit_sha`). Calls
  `PullRequestManager.find_merged_pr_by_head_sha` per SHA. A failed lookup is a warning; another
  SHA may still find the PR. No SHA → no GitHub call.
- `end_as_merged(run, branch, pr_number) -> int`: issue number from the branch name, passed
  explicitly to `apply_final_label(..., "merged", number)`, so the branch-linkage check (which
  fails after a merge) is skipped. No number → warning, no label, exit 0. Returning an `int`
  makes the runtime skip its success label; auto-merge is skipped as well.
  - Decision: a failed label write returns `apply_final_label`'s exit code (1 after its retry),
    the same as every other label path.
- Check-problem wording: one table `CHECK_PROBLEM_TEXTS` in `steps.py`, key → `(verdict, reason)`.
  `verdict_for` uses the verdict on `dirty`; `verdict_abort` uses the reason for the Reason field
  and for the log message. Stage/Error are not used (removed by `failed_parts`).

### Labels and docs

- `status-99:merged` description: "PR merged automatically after CI passed" → "PR merged"
  (`labels.json` and the workflow matrix HTML).
- Docs describe the retry, the merged end, and the check-problem wording.

## Files to modify

| File | Change |
|---|---|
| `src/mcp_coder/workflow_steps/rebase/git_only.py` | `CheckProblem` type, `RebaseOutcome.check_problem` |
| `src/mcp_coder/workflow_steps/rebase/check_loop.py` | `LoopResult.check_problem`; baseline `CheckRunError` caught in `verify_and_fix` |
| `src/mcp_coder/workflow_steps/rebase/engine.py` | `_end(check_problem=...)`, set in `_verify` and the `CheckRunError` branch |
| `src/mcp_coder/workflow_steps/rebase/fallback.py` | carry `check_problem` |
| `src/mcp_coder/workflows/fix_conflict/steps.py` | `CHECK_PROBLEM_TEXTS`, `verdict_for`, `verdict_abort`, `merge_verdict` (retry, shas, merged), `log_second_round`, `head_sha`, `find_merged_pr`, `end_as_merged` |
| `src/mcp_coder/workflows/fix_conflict/core.py` | two rounds, SHA list, merged end |
| `src/mcp_coder/config/labels.json` | `status-99:merged` description |
| `docs/processes-prompts/github_Issue_Workflow_Matrix.html` | `status-99:merged` description |
| `docs/processes-prompts/processes/71-pr-follow-up.md` | status-74 meaning, failure-exit row, flow chart |
| `docs/cli-reference.md` | `fix-conflict` outcome list |
| `docs/getting-started/label-setup.md` | status-74 and status-99 rows |
| `docs/processes-prompts/claude_cheat_sheet.md` | status-74 row, `status-99:merged` sentence |

Tests modified: `tests/workflow_steps/rebase/test_check_loop.py`, `test_engine.py`,
`test_engine_regression.py`, `test_fallback.py`, `tests/workflows/fix_conflict/test_core.py`,
`test_steps.py`, `test_phase_lines.py`, `test_output_lines.py` (step 2 changes its expected
failure message; step 4 adds patches only if a no-PR path now reaches GitHub).

No new modules or packages are created.

## Steps

1. Check-problem signal through the rebase engine
2. fix-conflict wording for check problems
3. Retry once when main moved
4. Merged-PR lookup and merged end
5. `status-99:merged` label description
6. Docs
