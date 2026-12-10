# Step 1 — PR-range gates for the branch why-line and the held rule

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> TDD: add the test cases in `tests/hub/core/assess/test_pr_cell.py` and
> `tests/hub/core/assess/test_attention.py` first and run them. Only the S07 / no-status
> `test_branch_not_resolved` variants and `"status-07 held problems ignored"` are expected
> to fail first; the new `"status-07 untrusted author"` and `"status-07 untrusted feedback"`
> cases already pass, because those rules have no gate. Then change `src/mcp_coder/hub/core/assess/pr_cell.py` and
> `src/mcp_coder/hub/core/assess/attention.py`. Keep the change minimal. Run mypy, ruff
> and the tests of both changed modules (unit filter from CLAUDE.md). Format the code
> and make exactly one commit.

## Precondition

`PR_RANGE_IDS` must exist in `src/mcp_coder/hub/core/sources/pr_health.py`. If it doesn't,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/assess/attention.py`
- `tests/hub/core/assess/test_pr_cell.py`
- `tests/hub/core/assess/test_attention.py`

## WHAT

`pr_cell.py`, next to `is_held`:

```python
def in_pr_range(draft: RowDraft) -> bool:
    """Return whether the row's resolved status is in the PR range; no status = outside."""
    return draft.status is not None and draft.status.internal_id in PR_RANGE_IDS
```

Change the import to `from ..sources.pr_health import PR, PR_RANGE_IDS`.

`attention.py`:

```python
def _pr_rules(
    health: PrHealth, held: bool, is_10: bool, in_range: bool, draft: RowDraft
) -> None:
```

Change the import to `from .pr_cell import in_pr_range, is_held`.

## ALGORITHM

`PrCellContributor.contribute`:
```
if health.branch_status in ("not_found", "ambiguous") and in_pr_range(draft):
    draft.why.append(f"no PR: branch {health.branch_status}")
# everything else unchanged
```

`_pr_rules`: only the held rule changes:
```
if held and in_range and (problems := automated + review):
    draft.raise_attention(RED, "held: automation won't handle ...")
# is_10 rules and untrusted author / feedback rules unchanged
```

`AttentionContributor.contribute`:
```
is_10 = status is not None and status.internal_id == "pr_created"
_pr_rules(health, is_held(facts, ctx), is_10, in_pr_range(draft), draft)
```

Docstrings: update `PrCellContributor.contribute` ("…when the branch is not resolved and
the status is in the PR range"). `_pr_rules` docstring: one line noting that the held rule
applies only in the PR range.

## DATA

No new data structures. `in_pr_range` returns `bool`; `RowView.why` and
`attention_reasons` change only as described above.

## Tests, written first

`tests/hub/core/assess/test_pr_cell.py`:
- Add `S07 = "status-07:code-review"` and `_label("code_review", S07, "human_action")` to
  `CONFIG["workflow_labels"]`.
- Parametrize `test_branch_not_resolved` over `branch_status` × `(labels, shown)`:
  `((S10,), True)`, `((S07,), False)`, `((), False)`. Assert that
  `f"no PR: branch {branch_status}"` is in `row.why` exactly when `shown` is true.

`tests/hub/core/assess/test_attention.py`, three new `test_pr_rule` cases (add the ids):
- `"status-07 untrusted author"`: the untrusted-author health of the existing case, labels
  `(S07,)` → `DARK_RED`, `("untrusted PR author @stranger",)`.
- `"status-07 untrusted feedback"`: the untrusted-feedback health of the existing case,
  labels `(S07,)` → `DARK_RED`, `("untrusted PR feedback from @alice, @bob",)`.
- `"status-07 held problems ignored"`:
  `replace(GREEN, mergeable_state="dirty", ci_conclusion="failure", alerts=(ALERT,), trusted_feedback=True)`,
  labels `(S07, BLOCKED)` → `Attention.NONE`, `()`. This covers the held rule, the
  YELLOW rule and the RED review rule outside the range / status-10 in one case.
  (S07 has no `attention` in the default `_config()`.)
- The existing `"held status-82 CI failing"` case already covers the held rule inside the
  range at a non-10 status. Keep it as is.

## Checks and commit

mypy, ruff, pytest on `tests/hub/core/assess/test_pr_cell.py` and
`tests/hub/core/assess/test_attention.py` with the unit filter. Run `run_format_code`,
then one commit:
`feat(hub): limit branch why-line and held rule to the PR range`.
