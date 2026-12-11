# Step 1 — `_check_ci` reads branch CI through the PR cache; remove `ci_manager`

One commit: tests + implementation + checks passing. Must be one commit:
removing `CIResultsManager` from `checks.py` / `hub/core/sources/pr_health.py`
makes every `monkeypatch.setattr(<module>.CIResultsManager, …)` raise.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement Step 1 only: first update the tests as listed under "Tests (write
> first)", then the source changes under "Implementation". Keep changes
> minimal — no refactoring beyond what is listed. Run the quality checks and
> make exactly one commit.

## Precondition

The installed mcp-workspace must provide `PullRequestCache.branch_ci_status`
(check with `mcp__mcp-tools-py__search_library_files(scope="mcp_workspace",
pattern="def branch_ci_status")`). If it is missing, write one line to
`pr_info/.blocked.txt` and stop. Never work around it with `getattr` or
`# type: ignore`.

## Tests (write first)

### `tests/workflows/pr_health/test_assess.py`

- `_pr_cache()`: add `pr_cache.branch_ci_status.return_value = {"run": {}, "jobs": []}`
  (an unconfigured mock would leak a `MagicMock` into `ci_status`).
- `_call(...)`: drop the `ci_manager` parameter and the `ci_manager=` kwarg.
- `TestResolvePrTarget::test_pr_lookup_raises_keeps_branch_and_checks_ci_live`
  → rename `test_pr_lookup_raises_keeps_branch_and_checks_branch_ci`. Drop the
  `ci_manager` mock and `assert health.ci_status == "none"` (no CI value is
  promised after a failed PR lookup). Assert
  `pr_cache.branch_ci_status.assert_called_once_with("3-fix")`; keep the
  branch / `pr_number` / `lookup_error == ("pr",)` / log assertions.
- New sibling `TestResolvePrTarget::test_pr_lookup_and_branch_ci_raise_record_pr_and_ci`
  (`caplog` fixture). Docstring: "A failed PR lookup followed by a failed
  branch-CI lookup records both; no CI value." `pr_cache = _pr_cache()`,
  `pr_cache.find_pr.side_effect = RuntimeError("boom")`,
  `pr_cache.branch_ci_status.side_effect = RuntimeError("boom")`; call
  `_call(_make_issue(3), _branch_cache(BranchLookup("found", "3-fix")), pr_cache)`
  under `caplog.at_level(logging.WARNING, logger=ASSESS)`. Assert
  `health.lookup_error == ("pr", "ci")`, `health.ci_status is None`, and a
  WARNING record containing `"Failed to look up PR for issue #3"` and one
  containing `"Failed to check CI status for issue #3"`.
- `TestCheckCi::test_without_pr_checks_live` → rename
  `test_without_pr_checks_branch_ci`. Set
  `pr_cache.branch_ci_status.return_value = {"run": run, "jobs": []}`; assert
  `pr_cache.branch_ci_status.assert_called_once_with("123-fix")` and
  `pr_cache.ci_status.assert_not_called()`.
- `TestCheckCi::test_with_pr_uses_cache`: drop `ci_manager`; replace its
  assertion with `pr_cache.branch_ci_status.assert_not_called()`.
- `TestCheckCi::test_exception_leaves_ci_unchecked`: add a `caplog` fixture;
  `pr_cache = _pr_cache()`, `pr_cache.branch_ci_status.side_effect =
  RuntimeError("boom")`; run under `caplog.at_level(logging.WARNING,
  logger=ASSESS)`. Keep the CI-None / `lookup_error == ("ci",)` assertions and
  add: a WARNING record containing `"Failed to check CI status for issue #123"`.
  Docstring: "A branch-CI exception is logged and recorded; CI stays unchecked."
- Delete `TestCheckCi::test_live_lookup_failed_records_ci_without_log` (the
  `lookup_failed` path no longer exists).
- The full-mode `assess_pr(...)` call near the file end: drop
  `ci_manager=MagicMock(),`.

### `tests/workflows/pr_health/test_assess_full_mode.py`, `_review_comments_helpers.py`

- Drop `ci_manager=MagicMock(),` from the `assess_pr(...)` calls. Remove
  `MagicMock` imports only if they become unused.

### `tests/workflows/pr_health/test_checks.py`

- `_default_mocks() -> tuple[MagicMock, MagicMock, MagicMock]`: remove the
  `ci_manager` mock; add
  `pr_cache.branch_ci_status.return_value = {"run": {}, "jobs": []}`; return
  `issue_manager, branch_cache, pr_cache`. Update the docstring.
- `_patch_env(...)`: remove the `ci_manager` kwarg and the
  `CIResultsManager` monkeypatch line.
- `_setup(...)`: return type and docstring `(issue_manager, branch_cache, pr_cache)`;
  unpack / pass three mocks.
- Unpacking sites — mechanical replaces (use `replace_all` per pattern, in this
  file and the files of the next section):

  | old | new |
  |---|---|
  | `issue_manager, _, _, pr_cache =` | `issue_manager, _, pr_cache =` |
  | `_, _, _, pr_cache =` | `_, _, pr_cache =` |
  | `_, branch_cache, _, pr_cache =` | `_, branch_cache, pr_cache =` |
  | `_, branch_cache, _, _ =` | `_, branch_cache, _ =` |
  | `_, _, ci_manager, pr_cache =` | `_, _, pr_cache =` |
  | `issue_manager, _, ci_manager, pr_cache =` | `issue_manager, _, pr_cache =` |
  | `issue_manager, branch_cache, ci_manager, pr_cache =` | `issue_manager, branch_cache, pr_cache =` |
  | `_, branch_cache, ci_manager, pr_cache =` | `_, branch_cache, pr_cache =` |

- `test_dirty_pr_skips_ci_and_review_checks`,
  `test_no_branch_skips_pr_and_ci_lookups`: replace
  `ci_manager.get_latest_ci_status.assert_not_called()` with
  `pr_cache.branch_ci_status.assert_not_called()`.
- `test_no_pr_found_checks_ci_live` → rename
  `test_no_pr_found_checks_branch_ci`; docstring "No open PR: branch CI is
  checked, conflict and review are not."; assert
  `pr_cache.branch_ci_status.assert_called_once_with("999-fix")`.
- `test_non_status_10_issues_build_no_managers`: delete the three
  `mock_ci_manager_cls` lines.
- `test_trusted_commenters_read_once_per_poll`: drop `ci_manager` from the
  unpacking and the `_patch_env` call.
- `test_pr_lookup_raises_still_checks_ci_via_check_pr_health`: docstring "A
  PR-lookup failure still runs the branch-CI check, but no PR-based check.";
  assert `pr_cache.branch_ci_status.assert_called_once_with("999-fix")`.

### Other `tests/workflows/pr_health/test_checks_*.py`

- `test_checks_alerts.py`, `test_checks_escalations.py`,
  `test_checks_selection.py`, `test_checks_untrusted_warnings.py`: unpacking
  replaces only (table above).
- `test_checks_pr_cache.py`: unpacking replaces, plus
  - `test_all_six_queries_go_to_cache` and
    `test_rate_limit_from_find_pr_propagates`:
    `pr_cache.branch_ci_status.assert_not_called()` instead of the
    `get_latest_ci_status` assertion;
  - `test_find_pr_error_degrades_to_ci_only_and_continues`:
    `pr_cache.branch_ci_status.assert_called_once_with("999-fix")`.
- `test_checks_rate_limit.py`:
  - parametrize becomes `(1, "lookup"), (2, "find_pr"), (2, "mergeable_state"),
    (2, "ci_status"), (2, "branch_ci_status"), (2, "feedback")`;
  - `if method == "branch_ci_status": mocks[2].find_pr.return_value = None  # no open PR → branch CI`;
  - `test_escalate_label_limit_propagates`: unpacking replace.

### `tests/workflows/pr_health/test_checks_warm_cache.py`

- Remove the `ci_manager` mock (2 lines), its
  `monkeypatch.setattr(f"{CHECKS}.CIResultsManager", …)`, its entry in the
  `reset_mock` tuple and `ci_manager.get_latest_ci_status.assert_called_once_with("4-fix")`.
- After the first run (next to the `head_sha` count) add:

  ```python
  assert (
      sum(
          c.kwargs.get("branch") == "4-fix"
          for c in repo.get_workflow_runs.call_args_list
      )
      == 1
  )
  ```

- After the second run add the same expression `== 0`. The `== 1` guard keeps
  the `== 0` check from passing vacuously.
- If, with the implementation in place, the second-run count is not 0, do not
  weaken the assertion: write one line to `pr_info/.blocked.txt` and stop.

### `tests/hub/core/sources/test_pr_health.py`

- `fixture_env`: delete
  `monkeypatch.setattr(pr_health_module, "CIResultsManager", FakeManager)`.

## Implementation

### WHERE / WHAT

- `src/mcp_coder/workflows/pr_health/assess.py`
  - `assess_pr(issue, *, branch_cache, pr_cache, trusted, review_label_name,
    created_label_name, first_hit_only, log_level=logging.WARNING) -> PrHealth`
    — `ci_manager` removed.
  - `_check_ci(health, issue, branch, pr, pr_cache, log_level) -> PrHealth` —
    `ci_manager` removed.
  - Remove `CIResultsManager` from the `...mcp_workspace_github` import.
- `src/mcp_coder/workflows/pr_health/checks.py` `check_pr_health`: remove
  `ci_manager = CIResultsManager(repo_url=repo_url)`, `ci_manager=ci_manager`
  and the `CIResultsManager` import.
- `src/mcp_coder/hub/core/sources/pr_health.py` `_assess_repo`: remove
  `ci_manager = CIResultsManager(repo_url=url)`, `ci_manager=ci_manager` and
  the `CIResultsManager` import.

### ALGORITHM (`_check_ci`)

```
try:
    status = pr_cache.ci_status(pr, issue) if pr is not None
             else pr_cache.branch_ci_status(branch)
    run = status.get("run", {})
    return replace(health, ci_status=run.get("status") or "none",
                   ci_conclusion=run.get("conclusion"))
except Exception as exc:  # unchanged
    return _failed(health, "ci", "check CI status", issue, exc, log_level)
```

The `if pr is None and status.get("lookup_failed")` branch is deleted.

### DATA

- `branch_ci_status` returns `CIStatusData`: `{"run": RunData, "jobs": []}`,
  or `{"run": {}, "jobs": []}` when the branch has no runs (→ `ci_status ==
  "none"`). Errors raise; a rate limit raises `GitHubRateLimitError`, which
  `_failed` re-raises via `raise_if_rate_limited`.
- `PrHealth` is unchanged.

### Docstrings

- `assess_pr`: "Without an open PR only CI is checked (live, for the branch)."
  → "Without an open PR only CI is checked, for the branch."
- `_check_ci`: replace the first paragraph with: "With an open PR the status
  comes from ``pr_cache.ci_status``; without one (no PR, or the PR lookup
  failed) from ``pr_cache.branch_ci_status`` for ``branch``. No CI runs is
  stored as ``"none"``." Delete the `lookup_failed` sentence; keep the
  "Never raises …" paragraph and Returns.
- `hub/core/sources/pr_health.py` module docstring: after "…ignore the stored
  results of its known PR." add: "Branch CI of an issue without a PR is not
  bypassed: it is served from the cache until the branch's run marker moves."

Leave `workflow_steps/ci_polling.py`, `merge.py`, `merge_alerts.py`,
`create_pr/post_creation.py` and `vulture_whitelist.py` untouched.

## Quality checks

1. `mcp__mcp-tools-py__run_mypy_check`
2. `mcp__mcp-tools-py__run_ruff_check`
3. Targeted pytest with the unit marker filter from `.claude/CLAUDE.md`,
   `extra_args=["tests/workflows/pr_health", "tests/hub/core/sources/test_pr_health.py"]`.
4. Full unit suite once (same marker filter, no paths).
5. `mcp__mcp-tools-py__run_format_code`, then commit.

## Commit

Paths: the three source files and the test files listed above.

Message:

```
feat(pr_health): read no-PR branch CI through the PR cache

_check_ci uses PullRequestCache.branch_ci_status for issues without a
PR (also after a failed PR lookup) instead of the live
CIResultsManager.get_latest_ci_status. Branch-CI errors are now logged
and recorded as "ci"; rate limits still propagate. The unused
ci_manager parameter is removed from assess_pr and its callers.
```
