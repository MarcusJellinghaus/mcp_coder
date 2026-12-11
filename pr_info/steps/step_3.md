# Step 3 — create_pr: plain outcome lines (pre- and post-creation)

## LLM prompt

> Read `pr_info/steps/summary.md` (design sections 1–2, "Example lines") and this file,
> `pr_info/steps/step_3.md`. Steps 1–2 are done. Implement step 3 only: replace the two
> `Rebase result: %s` lines in create_pr. Tests first (TDD), then code. Run mypy, ruff and the targeted
> unit tests below, format, commit once.

## WHERE

- `src/mcp_coder/workflows/create_pr/pre_creation.py` — `_rebase_if_needed`, line `logger.log(OUTPUT, "Rebase result: %s", outcome.reason)`
- `src/mcp_coder/workflows/create_pr/post_creation.py` — `_check_mergeability_and_ci`, same line
- `tests/workflows/create_pr/test_output_lines.py`

## WHAT / HOW

Import `WARN_REASONS` and `rebase_outcome_line` from `mcp_coder.workflow_steps.rebase` in both modules.
Inline at each call site; keep the existing `push_failed` → `_reset_hard` and `branch_moved` comment logic
unchanged and in place. Both callers reset on `push_failed`, so the tail is always
`continuing without rebase`. `_attempt_rebase_and_push(project_dir)` keeps its call (no `start_*` args).

## ALGORITHM

```
outcome = _attempt_rebase_and_push(project_dir)
if not outcome.ok:
    level = logging.WARNING if outcome.reason in WARN_REASONS else OUTPUT
    logger.log(level, "%s; continuing without rebase",
               rebase_outcome_line(outcome, branch, PREFIX))
# PREFIX: "Before PR creation: " (pre; branch may be None) / "After PR creation: " (post; branch: str)
```

## DATA

Examples:
- pre, conflict (`("a.py",)`), OUTPUT: `Before PR creation: rebase stopped on conflicts (likely in 1 file(s): a.py); continuing without rebase`
- post, branch_moved (branch `5-feat`), WARNING: `After PR creation: origin/5-feat has commits this checkout does not have; continuing without rebase`
- `ok` → no line.

## Tests (write first) — `tests/workflows/create_pr/test_output_lines.py`

- Next to `test_behind_base_rebase_line` (same patches on `_PRE`): a conflict outcome
  `RebaseOutcome("conflict", "main", "abc1234", ("a.py",))` → OUTPUT lines contain exactly the pre conflict
  line above; no WARNING / ERROR record; the line does not match `SECTION_PATTERN`.
- Existing `ok` test: assert no line contains `Rebase result` and no extra OUTPUT line was added.
- Post-creation: call `_check_mergeability_and_ci` with `_poll_mergeable_state` patched to return `"dirty"`
  then `"dirty"`, `_attempt_rebase_and_push` patched to a conflict outcome, `get_latest_commit_sha`
  patched → OUTPUT contains
  `After PR creation: rebase stopped on conflicts (likely in 1 file(s): a.py); continuing without rebase`
  followed by `PR still has merge conflicts after rebase; skipping CI wait; handing to fix-conflict`.
- A `dirty_tree` outcome (pre) logs its line at WARNING.

## Checks

Unit filter from the summary; test paths `tests/workflows/create_pr`. Then mypy, ruff, format, commit.
