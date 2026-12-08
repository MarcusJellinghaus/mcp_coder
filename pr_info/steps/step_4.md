# Step 4 — Repo-URL mode in `merge.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`
> exactly. TDD: write `tests/workflow_steps/test_merge_repo_url.py` first, then
> the code. The bot path (a `Path` target) must behave exactly as before; all
> existing tests in `tests/workflow_steps/`, `tests/workflows/create_pr/`,
> `tests/workflows/fix_ci/` and `tests/workflows/fix_conflict/` stay unchanged
> and green. Run format, pylint, mypy, pytest (fast marker set, `-n auto`);
> commit once when all pass. If `mcp__mcp-workspace__check_file_size` reports `merge.py` above
> the limit, write one line to `pr_info/.blocked.txt` and stop — do not move
> code out of `merge.py`: the existing tests patch `merge.*` names, and a move
> would need re-exports.

## WHERE

- Modify: `src/mcp_coder/workflow_steps/merge.py`
- New tests: `tests/workflow_steps/test_merge_repo_url.py`

## WHAT

First parameter `project_dir: Path` → `target: Target` (positional use unchanged):

```python
def _pr_head_sha(target: Target, branch: str) -> str | None
def _wait_for_code_scanning(target: Target, pr_number: int, sha: str) -> str | None
def _check_alert_gate(target: Target, pr_number: int, sha: str) -> MergeOutcome | None
def run_auto_merge(target: Target, branch: str, *, verified_sha: str | None = None) -> MergeOutcome
def _failed(result, state=None, rebase=None, *, reason="merge_failed",
            extra: tuple[CommentField, ...] = ()) -> MergeOutcome
```

`resolve_merge_issue_number` is not part of the hub path — unchanged.

## HOW

- Managers: `PullRequestManager(**manager_kwargs(target))`,
  `CIResultsManager(**manager_kwargs(target))` — still the names imported in
  `merge.py`. A `Path` target becomes `project_dir=` instead of positional; no
  existing test asserts these constructors' arguments (checked:
  `tests/workflow_steps/test_merge*.py`).
- `url_mode = isinstance(target, str)`; the only branches on it:
  1. top of `run_auto_merge`: `url_mode and verified_sha is None` → `raise ValueError`.
  2. `_check_alert_gate`: a failed alert check (text from `_wait_for_code_scanning`
     or a non-rate-limit exception / unavailable) returns
     `MergeOutcome("pr_created", reason="alert_check_failed")` in URL mode
     (bot: `_alert_check_failed(...)` as today).
  3. merge result 409 in URL mode → `MergeOutcome("pr_created", reason="pr_changed")`.
  4. after `_poll_mergeable_state`, state `dirty` / `behind` in URL mode →
     `MergeOutcome("pr_created", reason=state)`; no rebase.
- Comment fields in URL mode: `extra = (("Branch", f"{branch} @ {verified_sha[:7]}"),)`
  set before the `try`, plus `("PR", f"#{pr['number']}")` once the PR is found.
  Passed to `_failed(..., extra=extra)` and appended to the 401/403
  `merge_failed` fields. Bot mode: `extra = ()`.
- URL mode never reaches `get_latest_commit_sha`, `_poll_for_ci_completion`,
  `_attempt_rebase_and_push` or `_reset_hard` (sha is set; attempt 2 never runs).

## ALGORITHM (URL-mode differences in `run_auto_merge`)

```
if url_mode and verified_sha is None: raise ValueError("repo-URL mode needs verified_sha")
... head check / alert gate / merge as today ...
if url_mode and result["status"] == 409: return MergeOutcome("pr_created", reason="pr_changed")
state = _poll_mergeable_state(target, branch)
if url_mode and state in ("dirty", "behind"): return MergeOutcome("pr_created", reason=state)
if state not in ("dirty", "behind"): return _failed(result, state, extra=extra)
```

## DATA

Return values as in step 2; URL mode yields only `merged`, `pr_created`
(reasons `pr_changed`, `alerts_open`, `alert_check_failed`, `rate_limited`,
`dirty`, `behind`) or `merge_failed` (reason `merge_failed`).

## Tests (write first) — `tests/workflow_steps/test_merge_repo_url.py`

`URL = "https://github.com/o/r"`. Patch `PullRequestManager`, `CIResultsManager`,
`_poll_mergeable_state`, `time.sleep`; patch `get_latest_commit_sha`,
`_poll_for_ci_completion`, `_attempt_rebase_and_push`, `_reset_hard` and assert
each is **never** called.
- `PullRequestManager` called with `repo_url=URL`.
- Missing `verified_sha` → `ValueError`.
- Green path → `MergeOutcome("merged")`; `merge_pull_request(7, "squash", sha=SHA, commit_title=…)`.
- Head moved → `pr_created` / `pr_changed`.
- 409 → `pr_created` / `pr_changed`, no comment fields.
- 429 result → `pr_created` / `rate_limited`, reset `None`.
- Rate-limit exception → `rate_limited`, reset from the exception.
- Poll `dirty` / `behind` → `pr_created` / that reason, no rebase.
- 405 + poll `clean` → `merge_failed` with fields `Branch` = `"<branch> @ <sha7>"`, `PR` = `"#7"`.
- 401 `GithubException` → `merge_failed` with `Branch` field.
- Alert gate (unpatched, `_wait_for_code_scanning` patched to return a text) →
  `pr_created` / `alert_check_failed`; open alerts → `pr_created` / `alerts_open`.
