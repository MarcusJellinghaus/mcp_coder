# Step 5 — Shared merge check `check_merge`; `merge-pr` uses it

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`: add `MergeCheck` and `check_merge` to `src/mcp_coder/workflow_steps/merge_check.py` (tests first), then rewrite `_decide` in `src/mcp_coder/cli/commands/merge_pr.py` on top of it. `merge-pr` tokens, exit codes, stdout and log lines stay unchanged. One commit.

## WHERE

- `src/mcp_coder/workflow_steps/merge_check.py`
- `src/mcp_coder/cli/commands/merge_pr.py`
- `tests/workflow_steps/test_merge_check.py`, `tests/cli/commands/test_gh_tool_merge_pr.py`

## WHAT

```python
# merge_check.py
MergeReason = Literal[..., "ci_failed", "ci_not_green", "not_mergeable"]   # three new values

@dataclass(frozen=True)
class MergeCheck:
    """Result of check_merge: ready (reason None) or why not."""
    reason: MergeReason | None = None
    detail: str | None = None                 # alert_check_failed: why
    feedback: PRFeedback | None = None        # what the alert gate read
    mergeable_state: str | None = None        # when judge_mergeable polled it
    rate_limit_reset: datetime | None = None  # rate_limited from the alert gate

    @property
    def ready(self) -> bool: return self.reason is None

def check_merge(
    target: Target,
    branch: str,
    number: int,
    sha: str | None,
    *,
    wait_ci: bool = False,
    judge_mergeable: bool = False,
) -> MergeCheck:
    """Run the merge checks on one PR and SHA; logs nothing of its own."""
```

## HOW

- `check_merge` calls the module-level names `check_ci_on_sha`, `run_alert_gate` (from `merge_alerts`), `poll_mergeable_state` (from `workflow_steps.rebase`) and `pr_head_sha`, so tests patch them in `merge_check`.
- Exceptions from these calls (rate limits, 401/403, others) propagate; the callers keep their own handling.
- `_decide` in `merge_pr.py` (keep it, or split it, at C901 ≤ 15; drop `pylint: disable=too-many-return-statements` if no longer needed):

```
pr lookup, draft, first review read (review_block on a fresh get_pr_feedback) — unchanged
check = check_merge(target, branch, number, sha, wait_ci=True, judge_mergeable=True)
reason == "rate_limited"                       → raise RuntimeError("GitHub rate limit hit while reading code-scanning alerts")
reason in ("dirty", "behind", "not_mergeable") → refused: _mergeable_token(check.mergeable_state)
reason in (None, "pr_changed")                 → token from review_block(check.feedback); refused when set
                                                 # interim: keeps "threads" ahead of "head-moved"; step 8 removes it
reason == "ci_not_green"                       → warning "No passed CI run on %s"
reason == "alert_check_failed"                 → warning "Alert check failed: %s" with check.detail
reason == "pr_changed"                         → warning "PR #%d head moved away from %s"
other reasons                                  → refused: _TOKENS[reason]
ready                                          → squash_merge, mapped as in step 4
```

Token map additions: `ci_failed` → `ci-failed`, `ci_not_green` → `ci-not-green`, `alerts_open` → `alerts`, `alert_check_failed` → `alerts-unavailable`, `pr_changed` → `head-moved`.

- `merge_pr.py` no longer imports `check_ci_on_sha`, `run_alert_gate`, `poll_mergeable_state` or `pr_head_sha`.

## ALGORITHM

```
if wait_ci:
    verdict = check_ci_on_sha(target, branch, sha)
    if verdict != "green": return MergeCheck("ci_failed" if verdict == "failed" else "ci_not_green")
if sha is None: return MergeCheck("pr_changed")
gate = run_alert_gate(target, number, sha); if gate.verdict != "clear": return MergeCheck(<alert_check_failed|alerts_open|rate_limited>, gate.detail, gate.feedback, rate_limit_reset=gate.rate_limit_reset)
state = poll_mergeable_state(target, branch) if judge_mergeable else None
if judge_mergeable and state not in READY_STATES: return MergeCheck(state if state in ("dirty", "behind") else "not_mergeable", feedback=gate.feedback, mergeable_state=state)
if pr_head_sha(target, branch) != sha: return MergeCheck("pr_changed", feedback=gate.feedback, mergeable_state=state)
return MergeCheck(feedback=gate.feedback, mergeable_state=state)
```

(`sha is None` only happens for the bot when the local HEAD cannot be read: CI is judged first, as today.)

## DATA

- `MergeCheck` as above. Alert verdict → reason: `check_failed` → `alert_check_failed`, `alerts` → `alerts_open`, `rate_limited` → `rate_limited`.

## TESTS

Write first, in `tests/workflow_steps/test_merge_check.py` (patch `check_ci_on_sha`, `run_alert_gate`, `poll_mergeable_state`, `pr_head_sha` in `merge_check`):
- `wait_ci=False` → no CI poll; `wait_ci=True` with `failed` / `soft` → `ci_failed` / `ci_not_green`, no alert gate.
- `sha=None` after the CI wait → `pr_changed`, no alert gate.
- Each alert verdict → its reason, with detail, feedback and reset carried.
- `judge_mergeable=False` → no mergeable poll; `True` with `dirty`, `behind`, `blocked`, `None` → `dirty`, `behind`, `not_mergeable` (state `blocked` / `None` carried).
- Head moved after the gate → `pr_changed` with feedback; ready → feedback and state carried.
- A raised `GitHubRateLimitError` / 401 from the gate propagates.

Then `tests/cli/commands/test_gh_tool_merge_pr.py`: patch targets `check_ci_on_sha`, `run_alert_gate`, `poll_mergeable_state`, `pr_head_sha` move to `mcp_coder.workflow_steps.merge_check`. All assertions stay, including step 3's test.

Slow / integration tests: none.
