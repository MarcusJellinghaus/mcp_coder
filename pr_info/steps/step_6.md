# Step 6 — Hub merge actions on the shared check and attempt

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`: give the hub merge actions (`src/mcp_coder/hub/core/actions/merge.py`) their own checkout-free chain on top of `find_single_pr`, `check_merge` and `squash_merge`, and stop calling `run_auto_merge`. Extract the `merge_failed` comment-field builders in `src/mcp_coder/workflow_steps/merge.py` so the bot and the hub share them. Hub texts, labels and comment fields stay unchanged except for the decided head-check change. Tests first. One commit.

## WHERE

- `src/mcp_coder/hub/core/actions/merge.py`
- `src/mcp_coder/workflow_steps/merge.py` (field builders only; `run_auto_merge` keeps its repo-URL mode until step 7)
- `tests/hub/core/actions/test_merge.py`, `tests/hub/core/actions/test_merge_pr.py`

## WHAT

```python
# workflow_steps/merge.py — extracted from _failed and the 401/403 handler; _failed and run_auto_merge use them
def merge_failed_fields(
    result: MergeResult, state: str | None = None, rebase: RebaseOutcome | None = None
) -> tuple[CommentField, ...]: ...      # Stage, Error, Merge outcome, HTTP status, Mergeable state [, Reason, Base [, Next step]]
def auth_failed_fields(exc: Exception) -> tuple[CommentField, ...]: ...   # (("Stage", "Auto-merge"), ("Error", exception_summary(exc)))

# hub/core/actions/merge.py
class _HubMerge(NamedTuple):
    """Result of the hub's merge chain; reason None means merged."""
    reason: MergeReason | None
    fields: tuple[CommentField, ...] = ()
    rate_limit_reset: datetime | None = None

def _merge_chain(repo_url: str, branch: str, sha: str) -> _HubMerge: ...
def _message(merge: _HubMerge) -> str: ...     # replaces _message(outcome); same texts
```

## HOW

- `_run` and `_run_pr` call `_merge_chain(ref.repo_url, cell.branch, cell.head_sha)` inside their existing broad `try`.
- `_run`: `merged = merge.reason is None`. Only `merged` and `reason == "merge_failed"` write a label: build `MergeOutcome("merged")` or `MergeOutcome("merge_failed", merge.fields, reason="merge_failed")` and pass it to `finish_merge_outcome` as today. The rest of `_run` uses the label id `"merged"` / `"merge_failed"` where it used `outcome.label_id`.
- `_run_pr` never builds a `MergeOutcome` and never calls `finish_merge_outcome`.
- The info log lines keep their shape; the `→ %s (%s)` part shows `"merged"` or the reason.
- `_merge_chain` keeps logging why a merge failed or was skipped, with today's texts (the hub module's logger; `check_merge` logs nothing of its own):
  - head mismatch (looked-up PR or `check_merge` → `pr_changed`): warning `"Auto-merge skipped: PR head no longer matches verified %s"`;
  - alert check failed: warning `"Auto-merge alert check failed: %s"` with `check.detail`;
  - 409: warning `"Auto-merge skipped: PR changed (409)"`;
  - 429: warning `"Auto-merge stopped: GitHub returned 429"`;
  - `dirty` / `behind` after a refusal: warning `"Auto-merge skipped: PR is %s"`;
  - `merge_failed`: warning `"Auto-merge failed: %s (outcome=%s, status=%s, mergeable_state=%s)"` as `_failed` logs it; 401/403: `"Auto-merge failed: %s"` with `exception_summary(exc)`.
  - The "no single PR" warning stays in `find_single_pr`. Logged directly, so `_HubMerge` needs no detail field in this step.
- No `log_phase`: the hub path no longer logs `auto_merge` (decided).
- Imports: `find_single_pr`, `check_merge`, `squash_merge`, `MergeReason` from `workflow_steps.merge_check`; `MergeOutcome`, `merge_failed_fields`, `auth_failed_fields` from `workflow_steps.merge`; `poll_mergeable_state` from `workflow_steps.rebase`; `as_rate_limit`, `log_rate_limit_stop` from `workflow_utils.rate_limit`; `CommentField` from `workflow_utils.failure_handling`. Drop the `run_auto_merge` import.
- Update the module docstring: the hub runs the shared check and attempt at the verified head SHA, no rebase, no checkout.

## ALGORITHM

```
extra = (("Branch", f"{branch} @ {sha[:7]}"),)
try:
    pr = find_single_pr(repo_url, branch)
    if pr is None or pr["head_sha"] != sha: return _HubMerge("pr_changed")        # head compared without a GitHub call
    extra += (("PR", f"#{pr['number']}"),)
    check = check_merge(repo_url, branch, pr["number"], sha)
    if not check.ready: return _HubMerge(check.reason, rate_limit_reset=check.rate_limit_reset)
    attempt = squash_merge(repo_url, pr, sha)
    kind → merged: _HubMerge(None); pr_changed / rate_limited: _HubMerge(kind)
    state = poll_mergeable_state(repo_url, branch) if kind == "refused" else None
    if state in ("dirty", "behind"): return _HubMerge(state)
    return _HubMerge("merge_failed", merge_failed_fields(attempt.result, state) + extra)
except Exception as exc:
    rate limit → log_rate_limit_stop; _HubMerge("rate_limited", rate_limit_reset=reset)
    GithubException 401/403 → _HubMerge("merge_failed", auth_failed_fields(exc) + extra)   # no PR field before a successful lookup
    else raise                                                                            # the action's "merge error: ..." text
```

## DATA

- `_HubMerge` as above. Texts unchanged: `_REASON_TEXT`, the rate-limit texts, `merge failed: <Error or 'see log'>`, `merged PR #N`, `— label update failed`.

## TESTS

Write first:
- Replace the fakes in `tests/hub/core/actions/test_merge.py` and `test_merge_pr.py`: they monkeypatch `find_single_pr`, `check_merge`, `squash_merge` and `poll_mergeable_state` in the action module and return neutral values (a PR dict, `MergeCheck(...)`, `MergeAttempt(...)`, a state). `finish_merge_outcome` and `update_issue_labels_in_cache` stay faked as today. Existing cases script the neutral values that lead to the same outcome; their assertions stay.
- Move the outcome cases of `tests/workflow_steps/test_merge_repo_url.py` here (that file is deleted in step 7):
  - managers get the repo URL;
  - green path merges with `commit_title="<title> (#N)"`;
  - head moved after the gate (`check_merge` → `pr_changed`);
  - 409 → `pr_changed`, no mergeable poll;
  - 429 → rate-limit text, reset unknown;
  - rate-limit exception → reset carried into the text;
  - `dirty` / `behind` after a refusal → their texts, no label;
  - 405 + `clean` → `merge_failed` with `Branch`, `PR`, `Mergeable state` in the fields given to `finish_merge_outcome`;
  - 401 from the merge → `merge_failed` with `Branch` and `PR`;
  - alert check failed and open alerts → their texts, no label, no comment.
- New cases:
  - the looked-up PR's `head_sha` differs from the verified SHA → "PR changed — not merged", `check_merge` not called;
  - no single PR → same text;
  - 401 from the PR lookup → `merge_failed` fields with `Branch` but no `PR`;
  - `check_merge` called without `wait_ci` / `judge_mergeable`;
  - each skip / failure above logs its warning (`caplog`), the alert-check failure with its detail.
- Workflow-step tests stay green with the extracted field builders (`tests/workflow_steps/test_merge.py`, `test_merge_reasons.py`, `test_merge_repo_url.py`).
- Slow / integration tests: `tests/hub/ui/test_merge_ui.py` (`hub_ui_integration`, local only).
