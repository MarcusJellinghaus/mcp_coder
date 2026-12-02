# Step 1 — Neutral merge helpers in `merge.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Follow TDD: write `tests/workflow_steps/test_merge_helpers.py` first, then refactor
> `src/mcp_coder/workflow_steps/merge.py`. Do **not** edit the existing
> `tests/workflow_steps/test_merge*.py` files — they must pass unchanged. Run pylint, pytest
> (fast unit set, `-n auto`), mypy, lint-imports, tach, format and `check_file_size`; all must
> pass. One commit.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py` — add `PRFeedback` to the `pr_types` import block and to `__all__` (PR section).
- `src/mcp_coder/workflow_steps/merge.py` — new helpers, `_check_alert_gate` becomes a mapper, `run_auto_merge` uses the helpers.
- `tests/workflow_steps/test_merge_helpers.py` — new.

## WHAT

```python
CiVerdict = Literal["green", "failed", "soft"]
AlertVerdict = Literal["clear", "alerts", "check_failed", "rate_limited"]

@dataclass(frozen=True)
class AlertGateResult:
    verdict: AlertVerdict
    detail: str | None = None          # failure reason for "check_failed"
    feedback: PRFeedback | None = None # the get_pr_feedback result, when it was read

def check_ci_on_sha(project_dir: Path, branch: str, sha: str | None) -> CiVerdict: ...
def pr_head_sha(project_dir: Path, branch: str) -> str | None: ...   # rename of _pr_head_sha
def run_alert_gate(project_dir: Path, pr_number: int, sha: str) -> AlertGateResult: ...
def squash_merge(project_dir: Path, pr: PullRequestData, sha: str) -> MergeResult: ...
```

Add `AlertGateResult`, `check_ci_on_sha`, `pr_head_sha`, `run_alert_gate`, `squash_merge` to
`__all__`. Keep `_check_alert_gate`, `_wait_for_code_scanning`, `_alert_check_failed` and the
`_poll_mergeable_state` import in `merge.py` (tests patch these names).

## HOW

- `pr_head_sha`: rename `_pr_head_sha` with `mcp__mcp-tools-py__rename_symbol` (no test uses the old name). Body unchanged.
- `check_ci_on_sha`: body moved out of `run_auto_merge`; still calls `_poll_for_ci_completion(CIResultsManager(project_dir), branch, expected_sha=sha)` through the module names. **No logging inside** — callers log.
- `run_alert_gate`: body of today's `_check_alert_gate`, returning verdicts instead of `MergeOutcome`. Keeps inside: the `Auto-merge: %d open code-scanning alert(s) on PR #%d — not merging` OUTPUT line, the skipped-alerts warning, and `log_rate_limit_stop(rate_limit)` for a rate limit in `unavailable["alerts"]`. Raised rate limits and 401/403 still propagate. Keep the existing comment about not passing `include_alerts`.
- `_check_alert_gate`: thin mapper (signature and returns unchanged).
- `squash_merge`: the two OUTPUT lines and the `merge_pull_request` call moved out of `run_auto_merge`.
- `run_auto_merge`: replace the inline code with the helpers; its own log lines (`Auto-merge: CI failed on %s`, `Auto-merge skipped: no passed CI run for %s (soft pass)`, `Auto-merge skipped: PR head no longer matches verified %s`) stay in `run_auto_merge`, word for word.

## ALGORITHM

```
check_ci_on_sha: status, ok = _poll_for_ci_completion(CIResultsManager(pd), branch, expected_sha=sha)
                 if status is not None and not ok: return "failed"
                 return "green" if is_real_green(status, ok, sha) else "soft"

run_alert_gate:  try: reason = _wait_for_code_scanning(...); if reason: return (check_failed, reason)
                      feedback = PullRequestManager(pd).get_pr_feedback(pr_number)
                 except: rate limit / 401 / 403 -> raise; else return (check_failed, exception_summary(exc))
                 alerts unavailable: rate limit -> log_rate_limit_stop, (rate_limited, None, feedback)
                                     else (check_failed, exception_summary(exc), feedback)
                 feedback["alerts"] -> log OUTPUT line, (alerts, None, feedback)
                 skipped["alerts"] -> warning;  return (clear, None, feedback)

_check_alert_gate: gate = run_alert_gate(...)
                   check_failed -> _alert_check_failed(gate.detail or "unknown")
                   alerts / rate_limited -> MergeOutcome("pr_created");  clear -> None
```

`run_auto_merge` loop body after the refactor:

```
if sha is None:
    sha = get_latest_commit_sha(pd); verdict = check_ci_on_sha(pd, branch, sha)
    failed -> log "Auto-merge: CI failed on %s", return failing_ci
    soft   -> log "Auto-merge skipped: no passed CI run for %s (soft pass)", return pr_created
if sha is None or pr_head_sha(pd, branch) != sha: (unchanged warning) return pr_created
blocked = _check_alert_gate(pd, pr["number"], sha); if blocked: return blocked
result = squash_merge(pd, pr, sha)   # then the existing result mapping, unchanged
```

## DATA

- `CiVerdict` / `AlertVerdict` string literals, `AlertGateResult` frozen dataclass.
- `squash_merge` returns the library `MergeResult` dict unchanged
  (`merged`, `outcome`, `sha`, `message`, `status`).

## Tests (`tests/workflow_steps/test_merge_helpers.py`, written first)

Patch names in `mcp_coder.workflow_steps.merge` as the existing merge tests do. Keep it to the new
contract surfaces; use `pytest.mark.parametrize` tables.

- `check_ci_on_sha`: `(green run on sha, True)` → `green`; `(run, False)` → `failed`; `(None, True)` → `soft`; green run on another SHA → `soft`; `sha=None` → `soft`. Asserts `_poll_for_ci_completion` got `expected_sha=sha`.
- `pr_head_sha`: one PR → its `head_sha`; zero or two PRs → `None`.
- `run_alert_gate` (patch `time.sleep`, `CIResultsManager`, `PullRequestManager`):
  - clear → `verdict == "clear"` and `feedback` is the returned feedback;
  - open alert → `alerts` with feedback;
  - `unavailable["alerts"]` = non-rate-limit exception → `check_failed`, `detail` set, feedback set;
  - `unavailable["alerts"]` = rate limit (`GithubException(429, {"message": "nope"}, None)` or `RetryError("retries exhausted")`, as `test_merge_alerts.py` builds them) → `rate_limited`, and a log message containing `GitHub rate limit hit`;
  - code-scanning run concluded `failure` → `check_failed`, `feedback is None`;
  - `get_pr_feedback` raises `GithubException(401)` → propagates.
- `squash_merge`: calls `merge_pull_request(7, "squash", sha=SHA, commit_title="Add feature (#7)")` and returns its result unchanged (merged and refused cases).
