# Step 2 — `rescue_commit` returns reader-facing "Work saved" text

## LLM prompt

> Read `pr_info/steps/summary.md` (issue #1862), then implement
> `pr_info/steps/step_2.md` exactly: first update/add the tests in
> `tests/workflows/implement/test_check_loop_rescue.py`, then change
> `rescue_commit`. Keep its log lines unchanged. One commit for this step.

## WHERE

- `src/mcp_coder/workflows/implement/check_loop.py` — `rescue_commit`
- `tests/workflows/implement/test_check_loop_rescue.py`

## WHAT

`rescue_commit(project_dir: Path, reason: str) -> str` — signature unchanged.
Return values:

| Outcome | Return |
|---|---|
| `success=True` and no `commit_hash`, or `error_category == "nothing_to_commit"` | `"nothing uncommitted"` |
| pushed | `f"pushed {sha}"` (unchanged) |
| push failed | `f"committed {sha}, push failed — the commit is only in this checkout, not on the remote"` |
| other commit failure / exception | `f"commit failed: {error}"` (unchanged) |

Update the docstring's `Returns:` to list these values ("the `Work saved`
value for the failure comment").

## HOW

`commit_all_changes` returns a `CommitResult` dict whose `error_category` key
is always present (`"nothing_to_commit"` when git found nothing after
staging; same check as `workflows/review/handoff.py`).

## ALGORITHM

```
result = commit_all_changes(message, project_dir)
sha = result["commit_hash"]
if not sha and (result["success"] or result["error_category"] == "nothing_to_commit"):
    log info "Rescue commit: nothing to commit"; return "nothing uncommitted"
if not result["success"]: log error; return f"commit failed: {result['error']}"
if push_changes(project_dir): log info; return f"pushed {sha}"
log error; return f"committed {sha}, push failed — the commit is only in this checkout, not on the remote"
```

## DATA

Plain `str`; the outer `try/except` (never raises) stays.

## Tests (write first)

In `test_check_loop_rescue.py`:

- Add `"error_category": None` to every mocked `commit_all_changes` return
  dict (fixture, `_commit` helper, existing tests), matching the real shape.
- `test_push_failed`: expects
  `"committed abc1234, push failed — the commit is only in this checkout, not on the remote"`.
- `test_nothing_to_commit`: expects `"nothing uncommitted"`.
- New `test_git_nothing_to_commit`: return
  `{"success": False, "commit_hash": None, "error": "nothing to commit", "error_category": "nothing_to_commit"}`
  → `"nothing uncommitted"`, push not called.
- `test_commit_failed`: add `"error_category": "commit_failed"`; expectation
  unchanged.
