# Step 1: Shared blocker helpers and test case table

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement step 1 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and lint-imports. Fix until all pass. Produce exactly one commit.

## Precondition (first test)

`make_issue_data(blocked_by_open=0)` must work. If it raises `TypeError`
(`Unknown IssueData keys: ['blocked_by_open']`), the installed mcp-workspace predates
MarcusJellinghaus/mcp-workspace#431: write one line to `pr_info/.blocked.txt` (e.g.
`mcp-workspace in .venv predates #431: IssueData has no blocked_by_open`) and stop.

## WHERE

- `src/mcp_coder/workflow_utils/issue_helpers.py`
- `tests/github_factories.py`
- `tests/workflow_utils/test_issue_helpers.py`

## WHAT

```python
# issue_helpers.py
BLOCKED_BY_DEPENDENCY = "blocked by dependency"

def has_open_blocker(issue: IssueData) -> bool: ...
def ignore_reason(issue: IssueData, ignore_labels: Iterable[str]) -> str | None: ...
```

Add all three names to `__all__`. Update the module docstring's topic list (it lists what the
module holds). Import `Iterable` from `collections.abc`.

```python
# tests/github_factories.py
BLOCKER_CASES = [pytest.param(extra_labels, fields, reason, id=...), ...]  # no private pytest types
```

## HOW

- `issue_helpers.py` already imports `IssueData` from `mcp_coder.mcp_workspace_github`; no new
  module dependencies, so the `.importlinter` layers stay valid.
- `has_open_blocker` reads `issue.get("blocked_by_open")`, never `issue["blocked_by_open"]`.
  mypy accepts both, so only the field-missing tests enforce this.
- `BLOCKER_CASES` assumes the site's ignore-label config contains `blocked`. Sites add
  `extra_labels` to their own base labels and pass `fields` as `make_issue_data` overrides.

## ALGORITHM

```
has_open_blocker: return (issue.get("blocked_by_open") or 0) > 0

ignore_reason:
    ignore = {name.lower() for name in ignore_labels}
    for label in issue["labels"]: if label.lower() in ignore: return label
    if has_open_blocker(issue): return BLOCKED_BY_DEPENDENCY
    return None
```

## DATA

`BLOCKER_CASES` (argnames `("extra_labels", "fields", "reason")`):

| id | extra_labels | fields | reason |
|----|--------------|--------|--------|
| `label-only` | `["blocked"]` | `{}` | `"blocked"` |
| `native-only` | `[]` | `{"blocked_by_open": 2}` | `BLOCKED_BY_DEPENDENCY` |
| `both` | `["blocked"]` | `{"blocked_by_open": 1}` | `"blocked"` |
| `neither` | `[]` | `{"blocked_by_open": 0, "blocked_by_total": 1}` | `None` (blocker closed) |
| `field-missing` | `[]` | `{}` | `None` |
| `none` | `[]` | `{"blocked_by_open": None}` | `None` |
| `zero` | `[]` | `{"blocked_by_open": 0}` | `None` |

`make_issue_data()` without overrides has no `blocked_by_open` key (`create_empty_issue_data`
omits it), so `field-missing` needs no key deletion.

Give `BLOCKER_CASES` a short comment: what each tuple holds and that sites configure `blocked`
as an ignore label.

## TESTS (in `tests/workflow_utils/test_issue_helpers.py`, written first)

1. `test_make_issue_data_accepts_blocked_by_open`: `make_issue_data(blocked_by_open=0)` returns
   a dict with `blocked_by_open == 0` (the precondition above).
2. Parametrized over `BLOCKER_CASES`: `ignore_reason(make_issue_data(labels=["status-01:created",
   *extra_labels], **fields), ["blocked"]) == reason`.
3. Parametrized over `BLOCKER_CASES`: `has_open_blocker(...) == ((fields.get("blocked_by_open") or 0) > 0)`.
4. `ignore_reason` matches ignoring case, both ways: label `"Blocked"` with `["blocked"]` returns
   `"Blocked"`; label `"wait"` with `["Wait"]` returns `"wait"`.
5. `ignore_reason` accepts a set (`{"blocked"}`) and an empty list (`[]` with a native blocker →
   `BLOCKED_BY_DEPENDENCY`).

## Commit message

`feat(issues): add helpers for open native blockers`
