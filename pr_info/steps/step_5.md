# Step 5 — D1: step WARNINGs in `_attempt_rebase_and_push` move to INFO

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_5.md`. Steps 1–4 are done: every
> caller now logs its own outcome line at its own level. Implement step 5 only: in
> `_attempt_rebase_and_push` (`src/mcp_coder/workflow_steps/rebase.py`), change the three
> `logger.warning` calls in its own body to `logger.info`. Tests first (TDD), then code. Run mypy, ruff
> and the targeted unit tests below, format, commit once.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py` — `_attempt_rebase_and_push` body only
- `tests/workflow_steps/test_rebase.py`

## WHAT / HOW

Change level only; messages stay word for word (their detail — dirty file list, `base_missing` probe
detail, push-failure instruction "do not fetch and push with --force-with-lease" — stays at INFO):

1. `Skipping rebase: the working tree has staged or modified tracked files … %s` → `logger.info`
2. `Skipping rebase: %s` (base missing on origin) → `logger.info`
3. `Rebase succeeded but push failed - check origin/<branch> …` → `logger.info`

Unchanged: `_check_branch_not_moved` (WARNINGs), `Skipping rebase: could not read HEAD` (WARNING),
renormalize warnings, `no_base` DEBUG, `_reset_hard` ERROR. Adjust the docstring only if it mentions
these warnings.

## ALGORITHM

```
dirty   -> logger.info(<same message>, files); return RebaseOutcome("dirty_tree", ...)
missing -> logger.info("Skipping rebase: %s", missing_err); return RebaseOutcome("base_missing", target)
push    -> logger.info(<same message>); return RebaseOutcome("push_failed", target, sha)
```

## DATA

Return values unchanged.

## Tests (write first) — `tests/workflow_steps/test_rebase.py`

Update in place (keep the file under 750 lines — net zero or fewer lines):
- `test_dirty_tree` (~line 196): capture at `logging.INFO`; the message naming `src/a.py, src/b.py` is at
  INFO; no WARNING record.
- `test_push_failed` (~line 309): the push-failure message is at INFO; no WARNING record.
- `TestDirtyWorkingTreeGuard.test_dirty_tree_skips_rebase` and
  `test_ignored_artifact_alone_still_skips_rebase` (~lines 392–444): assert an INFO record and no WARNING.
- `TestMissingBaseGuard.test_missing_base_skips_rebase` (~line 504): capture at INFO; the record naming
  `epic/x` is at INFO; no WARNING record. Update its docstring ("with a warning" → "logged at INFO").
- Tests that expect WARNING from `_check_branch_not_moved` stay unchanged.

## Checks

Unit filter from the summary; test paths `tests/workflow_steps/test_rebase.py`,
`tests/workflows/rebase`, `tests/workflows/implement`, `tests/workflows/create_pr`. Then mypy, ruff,
format, commit.
