# Step 1 — `check_pr_health` returns its successful escalations

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> TDD: write `tests/workflows/pr_health/test_checks_escalations.py` first, then change
> `src/mcp_coder/workflows/pr_health/checks.py` and `__init__.py`, then adapt the existing direct
> calls of the `_check_*` helpers in the tests. Do not touch the coordinator in this step.
> Run pylint, mypy, ruff and the fast pytest suite (`-n auto`); all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/workflows/pr_health/__init__.py`
- `tests/workflows/pr_health/test_checks_escalations.py` (new)
- `tests/workflows/pr_health/test_checks.py` (`TestCheckCi._call`,
  `TestPrHealthOutput.test_failed_label_update_logs_no_output_line`)
- `tests/workflows/pr_health/test_checks_review_comments.py` (`TestCheckReviewComments._call`)
- `tests/workflows/pr_health/test_checks_review_comments_trust.py`
  (`TestCheckReviewCommentsTrust._call`)

## WHAT

```python
def _escalate(issue, issue_manager, to_label_id, to_label_name, repo_name,
              *, escalated: dict[int, str]) -> None: ...

def _check_merge_conflict(..., target_label_name: str, *, escalated: dict[int, str]) -> bool: ...
def _check_ci(..., target_label_name: str, *, escalated: dict[int, str]) -> bool: ...
def _check_alerts(..., trusted: frozenset[str], *, escalated: dict[int, str]) -> bool: ...
def _check_review_comments(..., trusted: frozenset[str], *, escalated: dict[int, str]) -> bool: ...

def check_pr_health(repo_name: str, repo_config: dict[str, str],
                    all_cached_issues: list[IssueData]) -> dict[int, str]: ...
```

- Keyword-only, **no default** (mypy then catches a missing argument).
- `_check_*` return values are unchanged (`True` = escalation attempted).
- Each `_check_*` passes `escalated=escalated` to its `_escalate` call(s).
- `__init__.py`: `from .checks import PR_CREATED_LABEL, check_pr_health`; add
  `"PR_CREATED_LABEL"` to `__all__`.

## ALGORITHM

```
_escalate:
    if update_workflow_label(...):
        update_issue_labels_in_cache(... old=PR_CREATED_LABEL, new=to_label_name)
        escalated[issue["number"]] = to_label_name
        logger.log(OUTPUT, ...)

check_pr_health:
    setup try: ... `return {}` on "no pr_issues" and in the except branch
    escalated: dict[int, str] = {}
    try: loop, pass escalated=escalated to all four _check_* calls
    finally: save caches (unchanged)
    return escalated
```

## DATA

- Return value: `dict[int, str]` — issue number → target label name
  (e.g. `{518: "status-71:merge-conflict"}`); only successful label updates; `{}` when nothing
  was escalated, no `status-10` issues, or setup failed.
- Docstring of `check_pr_health`: add a `Returns:` section stating the above.

## Tests (write first)

`tests/workflows/pr_health/test_checks_escalations.py`, reusing helpers from
`tests.workflows.pr_health.test_checks` (`REPO_CONFIG`, `MOCK_CI_LABELS_CONFIG`, `_make_pr_issue`,
`_setup`) and `MOCK_REVIEW_LABELS_CONFIG` from `_review_comments_helpers`. The autouse
`_no_cache_write` fixture in `tests/workflows/pr_health/conftest.py` already stubs the cache write.
Labels config for `update_workflow_label`: patch
`mcp_coder.workflow_utils.label_transitions.load_labels_config` with a config whose
`workflow_labels` combine `MOCK_CI_LABELS_CONFIG` (10, 71, 81) and the `status-91` entry of
`MOCK_REVIEW_LABELS_CONFIG`.

1. `test_successful_escalation_is_returned` — parametrized over three cases, each on issue `#999`:
   - `pr_cache.mergeable_state.return_value = "dirty"` → `{999: "status-71:merge-conflict"}`
   - `pr_cache.ci_status.return_value = {"run": {"status": "completed", "conclusion": "failure"}, "jobs": []}`
     → `{999: "status-81:failing-ci"}`
   - `pr_cache.alerts.return_value = {"alerts": [<any alert dict>], "skipped": None, "final": True}`
     → `{999: "status-91:pr-review-comments"}`
2. `test_failed_label_update_is_not_returned` — dirty PR,
   `issue_manager.transition_issue_label.return_value = False` → result `== {}`.
3. `test_returns_empty_dict_without_escalation` — parametrized:
   - issue without `status-10` (`_make_pr_issue(1, labels=["status-05:plan-ready"])`) with
     `REPO_CONFIG` → `{}`;
   - setup failure: `{"repo_url": "not-a-url"}` with `_make_pr_issue(1)` → `{}`.

Existing direct helper calls: add `escalated={}` as the last argument; no other change to those
tests.
