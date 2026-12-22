# Step 4 — New module `workflow_steps/merge_check.py`: shared helpers, PR lookup, review judgement, merge attempt

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`: create `src/mcp_coder/workflow_steps/merge_check.py` with the helpers moved from `merge.py`, the shared PR lookup, the review judgement moved from `merge_pr.py`, and `squash_merge` returning a `MergeAttempt`. The bot and `merge-pr` use them right away; their behaviour stays unchanged. Tests first in `tests/workflow_steps/test_merge_check.py`. One commit.

## WHERE

- New: `src/mcp_coder/workflow_steps/merge_check.py`, `tests/workflow_steps/test_merge_check.py`
- Deleted: `tests/workflow_steps/test_merge_helpers.py` (its classes move to `test_merge_check.py`)
- Modified: `src/mcp_coder/workflow_steps/merge.py`, `src/mcp_coder/cli/commands/merge_pr.py`, `src/mcp_coder/workflows/create_pr/post_creation.py` (import only), tests that import or patch the moved names.

## WHAT

Move with the refactoring tool (`move_symbol`, from `workflow_steps/merge.py` to `workflow_steps/merge_check.py`): `MergeReason`, `CiVerdict`, `is_real_green`, `check_ci_on_sha`, `pr_head_sha`, `squash_merge`. Then add:

```python
MergeReason = Literal[
    "pr_changed", "alerts_open", "alert_check_failed", "rate_limited",
    "dirty", "behind", "merge_failed",
    "threads", "changes_requested", "review_read_failed",   # new
]
AttemptKind = Literal["merged", "pr_changed", "rate_limited", "refused", "error"]
READY_STATES: frozenset[str] = frozenset({"clean", "has_hooks"})   # moved from merge_pr._READY_STATES

@dataclass(frozen=True)
class MergeAttempt:
    """One squash-merge call: neutral kind plus the library's result."""
    kind: AttemptKind
    result: MergeResult

def find_single_pr(target: Target, branch: str) -> PullRequestData | None: ...
def review_block(feedback: PRFeedback) -> MergeReason | None: ...
def squash_merge(target: Target, pr: PullRequestData, sha: str) -> MergeAttempt: ...
```

Module docstring: the merge check and merge attempt shared by auto-merge, the hub and `gh-tool merge-pr`; neutral results, no labels. `__all__` lists the public names; keep `merge.py`'s `__all__` in sync (`MergeOutcome`, `resolve_merge_issue_number`, `run_auto_merge`, …).

## HOW

- `merge.py` imports what it still uses from `merge_check` (`MergeReason`, `check_ci_on_sha`, `find_single_pr`, `pr_head_sha`, `squash_merge`). `merge_check.py` never imports `merge.py`.
- `run_auto_merge`: the PR lookup becomes `pr = find_single_pr(target, branch)`; `None` → `MergeOutcome("pr_created", reason="pr_changed")`. After `squash_merge`, use `result = attempt.result` and keep every condition as it is.
- `merge_pr.py`:
  - `_review_token` is replaced by `review_block` plus a token map: `{"threads": "threads", "changes_requested": "changes-requested", "review_read_failed": "review-read-failed"}`. Both review reads in `_decide` keep their place.
  - `_mergeable_token` uses `READY_STATES`.
  - Merge result: `kind == "merged"` → merged line; `"pr_changed"` → `head-moved` (same warning); `"rate_limited"` → the same `RuntimeError`; else `merge-refused:<status or 'error'>` from `attempt.result`.
- `post_creation.py` imports `is_real_green` from `merge_check` (the move tool updates it).

## ALGORITHM

```
find_single_pr:
  prs = PullRequestManager(**manager_kwargs(target)).find_pull_request_by_head(branch)
  if len(prs) != 1 or not prs[0]["head_sha"]: warn (today's "Auto-merge skipped: expected one open PR ..." text); return None
  return prs[0]

squash_merge: today's body, then
  kind = "merged" if outcome == "merged" else "pr_changed" if status == 409
         else "rate_limited" if status == 429 else "refused" if outcome == "refused" else "error"

review_block: today's _review_token body, returning "threads" / "changes_requested" / "review_read_failed";
  a rate limit in the threads or comments section still raises (`raise rate_limit from exc`)
```

## DATA

- `MergeAttempt(kind, result)`; `result` is the unchanged `MergeResult`.
- `find_single_pr` returns the PR or `None`.
- `review_block` returns `None` when the review state allows the merge.

## TESTS

Write first, in `tests/workflow_steps/test_merge_check.py`:
- `find_single_pr`: zero PRs, two PRs, one PR without head SHA → `None` with the warning; one PR → that PR; manager built with `manager_kwargs(target)` for a path and for a URL.
- `squash_merge`: kind for merged (200), 409, 429 (`outcome="error"`), 405 refused, 500 error, added to the moved `TestSquashMerge` (its existing case already pins the call arguments `"squash"`, `sha=`, `commit_title="<title> (#N)"`; do not duplicate it).
- `review_block`: clean → `None`; unresolved thread → `threads`; changes requested → `changes_requested`; `unavailable["threads"]` non-rate-limit → `review_read_failed`; `unavailable["comments"]` non-rate-limit → `None`; a rate limit in `threads` or `comments` raises `GitHubRateLimitError`.

Then update existing tests (patch targets and moved imports only, plus the `MergeAttempt` shape):
- Tests that patch `mcp_coder.workflow_steps.merge.PullRequestManager`, `.CIResultsManager` or `._poll_for_ci_completion` now patch them in `mcp_coder.workflow_steps.merge_check` (`test_merge.py`, `test_merge_reasons.py`, `test_merge_repo_url.py`, `test_merge_alerts.py`, `test_phase_lines_rebase_merge.py`, `tests/workflows/fix_ci/test_output_lines.py`; search `tests/` for `workflow_steps.merge` to find the rest).
- Move `TestCheckCiOnSha`, `TestPrHeadSha` and `TestSquashMerge` from `tests/workflow_steps/test_merge_helpers.py` into `test_merge_check.py` (tests mirror the source layout): patch targets point at `mcp_coder.workflow_steps.merge_check`; assertions on `squash_merge`'s return read `.result`. Delete `test_merge_helpers.py`.
- Move the `is_real_green` tests from `tests/workflow_steps/test_merge.py` into `test_merge_check.py` as well; `test_merge.py` drops `is_real_green` from its `workflow_steps.merge` import, and `test_merge_check.py` imports it from `merge_check`.
- `tests/cli/commands/test_gh_tool_merge_pr.py`: the `squash_merge` mock returns `MergeAttempt` values (kind matching each scripted result).
- If a test pins the logger name of a moved log line, it follows the new module's logger.
- Slow / integration tests: none.
