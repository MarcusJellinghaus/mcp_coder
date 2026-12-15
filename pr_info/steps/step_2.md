# Step 2 — `MISMATCH` cell and `newest_build_failed`

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Typed values in `hub/core`") and this file, `pr_info/steps/step_2.md`. Implement only this step, test first. Do not change any rule of `check_label_mismatch` or any existing why-line / attention text. One commit.

## WHERE

- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py` (modify)
- `src/mcp_coder/hub/core/assess/jenkins_cell.py` (modify)
- `tests/hub/core/assess/test_jenkins_mismatch.py`, `tests/hub/core/assess/test_jenkins_cell.py` (extend; use the existing test files of these contributors)

## WHAT

```python
# jenkins_mismatch.py
MISMATCH: CellKey[MismatchResult] = CellKey("mismatch")
"""The fired rule (M1, M2, M3 or waiting) and its reason; unset when no rule fires."""

# jenkins_cell.py
def newest_build_failed(cell: JenkinsCell | None) -> bool:
    """Return whether the row's newest build ended failure, unstable or aborted."""
```

## HOW

- `JenkinsMismatchContributor.contribute`: right after `result = check_label_mismatch(inputs)` and the `None` check, call `draft.set_cell(MISMATCH, result)`; the existing why-line / attention code stays as it is.
- `MismatchResult` is the existing frozen dataclass of `jenkins_operations/label_mismatch.py`; no new type.
- "Launch bot off" is not stored: front-ends read `snapshot.launch_repos.get("bot", ())` (same rule as `cycle_repos`, see `launch_repo_sets` in `hub/core/cycles/base.py`).
- `newest_build_failed` uses `PROBLEM_STATUSES` from `jenkins_operations/builds.py`.

## ALGORITHM

```
result = check_label_mismatch(inputs)
if result is None: return
draft.set_cell(MISMATCH, result)
... existing waiting / dark-red handling unchanged
newest_build_failed: return cell is not None and cell.status in PROBLEM_STATUSES
```

## DATA

- `MISMATCH` value: `MismatchResult(kind: Literal["M1","M2","M3","waiting"], reason: str)`.

## Tests (write first)

- A row firing M1 has `cells.get(MISMATCH).kind == "M1"` and the same reason as its attention reason; a `bot_pickup` row with nothing running or queued has kind `waiting` and the reason of its first why-line; a row with no rule firing has no `MISMATCH` cell.
- `newest_build_failed`: `None` → False; `success`, `running` → False; `failure`, `unstable`, `aborted` → True.
