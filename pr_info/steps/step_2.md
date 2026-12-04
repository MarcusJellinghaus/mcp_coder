# Step 2 — dispatch PR-health escalations in the same coordinator run

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 must be done: `check_pr_health` returns `dict[int, str]` and `workflows.pr_health`
> exports `PR_CREATED_LABEL`. If either is missing, write one line to `pr_info/.blocked.txt`
> and stop.
> TDD: fix the conftest fixture and write the new tests in
> `tests/cli/commands/coordinator/test_commands_pr_health.py` first, then change `_collect_work`
> in `src/mcp_coder/cli/commands/coordinator/commands.py`, then the two doc sentences.
> Run pylint, mypy, ruff, lint-imports and the fast pytest suite (`-n auto`); all must pass.
> One commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/commands.py`
- `tests/cli/commands/coordinator/conftest.py`
- `tests/cli/commands/coordinator/test_commands_pr_health.py`
- `docs/repository-setup/jenkins.md` (section "PR-health inside the gate")
- `docs/coordinator-vscodeclaude.md` (section "PR-health checks for `status-10:pr-created`")

## WHAT

```python
import copy
from ....workflows.pr_health import PR_CREATED_LABEL, check_pr_health

def _apply_escalations(
    issues: list[IssueData], escalated: dict[int, str]
) -> list[IssueData]:
    """Return the issues with each PR-health escalation applied as a label swap.

    Mirrors update_issue_labels_in_cache(old=status-10, new=target): escalated
    issues are shallow copies with a new labels list; other labels are kept.
    """
```

Change in `_collect_work`, `else:` branch only (the fetch `try` and the `except` fallback stay
exactly as they are):

```python
_log_multiple_status_labels(repo_name, all_issues)
if escalated := check_pr_health(repo_name, validated_config, all_issues):
    eligible_issues = _filter_eligible_issues(_apply_escalations(all_issues, escalated))
```

Docstring of `_collect_work`, PR-health paragraph: add that issues escalated by PR-health are
re-filtered with their new label (status-10 swapped for the target, as in the issue cache), so
`status-71` / `status-81` escalations are dispatched in the same run.

## ALGORITHM

```
_apply_escalations(issues, escalated):
    result = []
    for issue in issues:
        target = escalated.get(issue["number"])
        if target is None: result.append(issue); continue
        new = copy.copy(issue)
        labels = [l for l in issue["labels"] if l != PR_CREATED_LABEL]
        new["labels"] = labels if target in labels else labels + [target]
        result.append(new)
    return result
```

Never mutate `issue["labels"]` in place — the shallow copy shares that list with the cached dict.

## DATA

- Input `escalated`: `dict[int, str]` from `check_pr_health` (issue number → target label).
- Output: `list[IssueData]`, same length and order as the input; only escalated entries are new
  dicts.
- `eligible_issues` is **replaced** by the re-filtered list, never extended.

## Tests (write first)

`tests/cli/commands/coordinator/conftest.py`: `_no_pr_health` patches with `return_value={}`
(a bare `MagicMock` is truthy and would trigger the re-filter in every coordinator test).

`tests/cli/commands/coordinator/test_commands_pr_health.py`:
- `env` fixture: bind `patch(f"{_COMMANDS}.update_issue_labels_in_cache") as cache_update` and add
  `"cache_update": cache_update` to the `_Env` dict.
- Add constants `MERGE_CONFLICT = "status-71:merge-conflict"`, `FAILING_CI = "status-81:failing-ci"`,
  `REVIEW_COMMENTS = "status-91:pr-review-comments"`.
- Set the PR-health result per repo with
  `env["pr_health"].side_effect = lambda repo_name, *_: escalations.get(repo_name, {})`.

New tests in a class `TestSameRunDispatch`:

1. `test_escalated_issues_dispatched_in_same_run` — repo_a: `#1` `[PR_CREATED]` escalated to
   `MERGE_CONFLICT`, `#2` `[PR_CREATED]` escalated to `FAILING_CI`. Assert:
   - exit 0; dispatched numbers `== [2, 1]` (81 before 71, `PRIORITY_ORDER`);
   - dispatched issues' labels are `[FAILING_CI]` / `[MERGE_CONFLICT]`;
   - `env["cache_update"]` call kwargs contain `issue_number=2, old_label=FAILING_CI,
     new_label="status-82:fixing-ci"` and `issue_number=1, old_label=MERGE_CONFLICT,
     new_label="status-72:fixing-merge-conflict"`;
   - the original dicts in `env.issues["repo_a"]` still carry `[PR_CREATED]` (copies, no mutation).
2. `test_ready_pr_escalated_to_bot_pickup_not_dispatched` — `#7` `[READY_PR, PR_CREATED]`
   escalated to `MERGE_CONFLICT` → `env["dispatch"]` not called.
3. `test_ready_pr_escalated_to_review_still_dispatched` — `#7` `[READY_PR, PR_CREATED]`
   escalated to `REVIEW_COMMENTS` → dispatched once, issue `#7`, `workflow_name == "create-pr"`.

Existing tests stay green unchanged, in particular
`test_cache_failure_uses_direct_fetch_and_skips_pr_health`,
`test_filter_error_uses_direct_fetch_and_skips_pr_health`,
`test_rate_limit_from_pr_health_exits_0_without_dispatch`.

## Docs

- `docs/repository-setup/jenkins.md`, "PR-health inside the gate", after the first paragraph's
  sentences: add "`status-71` / `status-81` escalations are dispatched in the same run."
- `docs/coordinator-vscodeclaude.md`, list items 1 and 2: "(Jenkins runs `fix-conflict` in the
  same run)" / "(Jenkins runs `fix-ci` in the same run)".
- Leave other "next run" / "next poll" mentions unchanged (they describe re-detection).
