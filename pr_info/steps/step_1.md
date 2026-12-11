# Step 1 — `assess_open_pr` and optional `PrHealth.issue_number`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_1.md`). Write the tests first, then the code. Run mypy, ruff and
the pytest command below; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py` (modify)
- `src/mcp_coder/workflows/pr_health/checks.py` (modify only if mypy flags `issue_number`)
- `tests/workflows/pr_health/test_assess_open_pr.py` (new)

## WHAT

```python
@dataclass(frozen=True)
class PrHealth:
    issue_number: int | None          # was: int; None = PR without an issue
    ...

def assess_open_pr(
    pr: OpenPullRequest,
    *,
    pr_cache: PullRequestCache,
    ci_manager: CIResultsManager,
    trusted: frozenset[str],
    log_level: int = logging.WARNING,
) -> PrHealth: ...

def _assess_found_pr(  # shared tail of assess_pr and assess_open_pr
    health: PrHealth, issue: IssueData | None, pr: OpenPullRequest, *,
    pr_cache, ci_manager, trusted, review_label_name: str,
    created_label_name: str, first_hit_only: bool, log_level: int,
) -> PrHealth: ...

def _failed(health: PrHealth, check: str, action: str, exc: Exception, log_level: int) -> PrHealth
```

- `_check_merge_conflict`, `_check_ci`, `_check_alerts` and `_check_review_comments`
  take `issue: IssueData | None` and pass it to the `pr_cache` methods. Those methods
  already accept `None` (mcp-workspace#478).
- `_failed` drops its `issue` parameter. The subject comes from `health`:
  `issue #{health.issue_number}` when set, else `PR #{health.pr_number}`. The log text
  for issues stays `"Failed to <action> for issue #N: <exc>"`. Update every caller and
  any test that calls `_failed` directly.
- Change `_check_ci` only in the `issue` type: #1744 is also editing that function.

## HOW

- `assess_pr` keeps its public signature. After `_resolve_pr_target`: no branch → return
  as today; `pr is None` → return `_check_ci(health, issue, branch, None, ...)`;
  otherwise → `_assess_found_pr(health_with_pr_fields, issue, pr, ...)`.
- A helper `_with_pr(health, pr)` sets `pr_number`, `pr_author`, `head_sha`, `draft` and
  `base_branch` (the `replace(...)` that `assess_pr` does today).
- `_check_review_comments` with `issue is None`:
  - `dated` holds only `changes_requested` (no conversation comments);
  - no watermark and no `pr_cache.label_events` call;
  - every standing changes-requested review counts. The `approved` logic is unchanged.

## ALGORITHM

```
assess_open_pr(pr):
    health = _with_pr(PrHealth(None, branch=pr["head_branch"]), pr)
    return _assess_found_pr(health, None, pr, ..., review_label_name="",
                            created_label_name="", first_hit_only=False)
_assess_found_pr: merge conflict → (first hit?) → CI(pr) → (first hit?)
    → author_trusted → untrusted: return → alerts → (first hit?) → review comments
```

## DATA

`PrHealth` with `issue_number=None`, `branch=head_branch`, `branch_status=None`, the PR
fields, and the same verdict fields as `assess_pr` in full mode.

## Tests (write first) — `tests/workflows/pr_health/test_assess_open_pr.py`

Reuse the fakes or helpers of `tests/workflows/pr_health/test_assess_full_mode.py` /
`_review_comments_helpers.py` where they fit.

- Trusted author, clean PR: all verdicts filled, `issue_number is None`, `pr_number`
  set, `approved` filled.
- Untrusted author: `author_trusted False`; alerts and feedback are not requested.
- Feedback without an issue: a trusted conversation comment does **not** set
  `trusted_feedback`; a trusted unresolved thread does; a trusted changes-requested
  review does; `label_events` is never called.
- A check error is logged as `... for PR #<n>: ...` and named in `lookup_error`.
- The existing `assess_pr` tests still pass unchanged (shared tail).

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter from summary>], extra_args=["tests/workflows/pr_health"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
