# Step 2 — `MergeOutcome.reason` and `rate_limit_reset`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
> exactly. TDD: write `tests/workflow_steps/test_merge_reasons.py` first, then
> the code. Bot-path behaviour (labels, comment fields, exit codes) must not
> change; existing tests in `tests/workflow_steps/test_merge*.py` stay unchanged
> and green. Run format, pylint, mypy, pytest (fast marker set, `-n auto`);
> commit once when all pass.

## WHERE

- Modify: `src/mcp_coder/workflow_steps/merge.py`
- New tests: `tests/workflow_steps/test_merge_reasons.py`

## WHAT

```python
MergeReason = Literal[
    "pr_changed", "alerts_open", "alert_check_failed",
    "rate_limited", "dirty", "behind", "merge_failed",
]

@dataclass(frozen=True)
class MergeOutcome:
    label_id: str
    comment_fields: tuple[CommentField, ...] = ()
    reason: MergeReason | None = field(default=None, compare=False)
    rate_limit_reset: datetime | None = field(default=None, compare=False)
```

`_failed(result, state=None, rebase=None, *, reason: MergeReason = "merge_failed")`;
`_alert_check_failed(reason_text)` sets `reason="alert_check_failed"`.
Add `MergeReason` to `__all__`.

## HOW

Set `reason` (and `rate_limit_reset`) where each outcome is built; no mode logic:

| Site in `run_auto_merge` / `_check_alert_gate` | label | reason | reset |
|---|---|---|---|
| not exactly one PR / no head SHA | `pr_created` | `pr_changed` | – |
| head no longer matches `sha` | `pr_created` | `pr_changed` | – |
| alert gate: `unavailable` is a rate limit | `pr_created` | `rate_limited` | `rate_limit.reset_at` |
| alert gate: open alerts | `pr_created` | `alerts_open` | – |
| alert check failed (`_alert_check_failed`) | `merge_failed` | `alert_check_failed` | – |
| merge result 429 | `pr_created` | `rate_limited` | `None` |
| merge result 409 | `merge_failed` | `pr_changed` (via `_failed(..., reason="pr_changed")`) | – |
| merge result error / poll not dirty-behind / failed rebase | `merge_failed` | `merge_failed` | – |
| exception: rate limit | `pr_created` | `rate_limited` | `as_rate_limit(exc).reset_at` |
| exception: 401 / 403 | `merge_failed` | `merge_failed` | – |

Bot-only outcomes (`failing_ci`, soft-pass `pr_created`, `pr_merge_conflict`,
`merged`) keep `reason=None`.

## ALGORITHM

```
# only the constructor calls change, e.g.
if result["outcome"] == "error" and result["status"] == 429:
    return MergeOutcome("pr_created", reason="rate_limited")
if result["outcome"] == "error" or result["status"] == 409 or attempt == 2:
    return _failed(result, reason="pr_changed" if result["status"] == 409 else "merge_failed")
```

## DATA

`MergeOutcome.reason: MergeReason | None`, `MergeOutcome.rate_limit_reset: datetime | None`;
both excluded from equality.

## Tests (write first) — `tests/workflow_steps/test_merge_reasons.py`

Reuse the patching style of `tests/workflow_steps/test_merge.py` (patch
`PullRequestManager`, `CIResultsManager`, `get_latest_commit_sha`,
`_poll_for_ci_completion`, `_poll_mergeable_state`, `_attempt_rebase_and_push`,
`_reset_hard`, `_check_alert_gate`; call with `verified_sha`). One parametrised
test per row of the table asserting `label_id`, `reason`, `rate_limit_reset`:
- head moved, no PR, 429, 409, 405 → `merge_failed`, rate-limit exception with
  `GitHubRateLimitError("x", reset_at=dt)` → reset `dt`, 401 `GithubException`.
- `_check_alert_gate` (unpatched; patch `_wait_for_code_scanning` and
  `PullRequestManager.get_pr_feedback`): open alerts → `alerts_open`;
  rate-limited `unavailable["alerts"]` → `rate_limited` with its reset;
  `_wait_for_code_scanning` returns a text → `alert_check_failed`.
- `MergeOutcome("pr_created", reason="pr_changed") == MergeOutcome("pr_created")`.
