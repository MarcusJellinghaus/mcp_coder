# Step 3 — `run_rebase_workflow` levels and wording

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only, test
> first, in `src/mcp_coder/workflows/rebase.py`: mode-aware `_end`, mode-gated start / check-stage
> lines, INFO for the per-commit lines, file names in the `Resolving` line, and the
> `Force-pushed <branch> (with lease)` success reason. Adapt
> `tests/workflows/rebase/test_workflow.py`, `test_workflow_regression.py` and
> `test_workflow_safety_net.py`. Run mypy, ruff and the unit tests of `tests/workflows/rebase/`.
> One commit: `feat(rebase): mode-aware OUTPUT lines in run_rebase_workflow`.

## WHERE

- `src/mcp_coder/workflows/rebase.py`
- `tests/workflows/rebase/test_workflow.py`, `test_workflow_regression.py`,
  `test_workflow_safety_net.py`

## WHAT

```python
def _end(
    exit_code: int,
    reason: str,
    *,
    automated: bool = False,
    push_rejected: bool = False,
    branch_check: BranchCheck | None = None,
) -> RebaseRunResult
```

## HOW

- At the top of `run_rebase_workflow`:
  `end = functools.partial(_end, automated=automated)` and replace every `_end(` call in the
  function body with `end(` (keyword arguments unchanged).
  `stage_level = logging.INFO if automated else OUTPUT`.
- `logger.log(stage_level, "Starting automated rebase...")`, same for
  `"Running baseline checks..."` and `"Verifying no regression..."`.
- `"Rebasing %s onto origin/%s..."` and `"Skipping commit made redundant by rebase (already on base)..."`
  → `logger.info` (both modes).
- `"Resolving %d conflicted file(s) via LLM: %s"` with `len(others), ", ".join(others)` (OUTPUT).
- Push success: `logger.info("Force-pushing (with lease)...")` before `git_push`; on success
  `return end(0, f"Force-pushed {get_branch_name_for_logging(project_dir)} (with lease)")`.
- Unchanged: `N pre-existing failure(s) in baseline …` and `Fixing N regression(s) (attempt i/n)...`
  stay OUTPUT; all non-zero reason strings unchanged; the existing ERROR lines on failure paths stay.

## ALGORITHM (`_end`)

```
if exit_code != 0 and automated: logger.log(OUTPUT, "LLM rebase failed: %s", reason)
elif exit_code == 1 or push_rejected: logger.log(OUTPUT, "Aborted: %s", reason)
elif exit_code == 2: logger.error("%s", reason)
else: logger.log(OUTPUT, "%s", reason)
return RebaseRunResult(exit_code, reason, push_rejected, branch_check)
```

Update the `_end` docstring accordingly (automated: every non-zero exit is `LLM rebase failed:` at
OUTPUT; interactive: unchanged).

## DATA

`RebaseRunResult` unchanged in this step. Success reason is now
`"Force-pushed <branch> (with lease)"` (flows into `RebaseOutcome.llm_detail`).

## Tests (write first)

Use the existing `patched` fixture; call `run_rebase_workflow(tmp_path, provider="claude",
automated=True)` for automated variants (the module-level `_run` helper stays interactive).

- Interactive success: OUTPUT lines contain `Starting automated rebase...`,
  `Running baseline checks...`, `Verifying no regression...` and
  `Force-pushed feature (with lease)`; no `Force-pushing` and no `Rebasing ` at OUTPUT.
  (Update `test_output_logging_start_and_result`: it asserted `"force-pushed"` lowercase.)
- Automated success: none of the three stage lines at OUTPUT; they are at INFO.
- Automated, exit 1 (e.g. `patched.success_shape.return_value = False`): OUTPUT contains
  `LLM rebase failed: git state does not corroborate a successful rebase; pre-rebase state restored`;
  no `Aborted:`.
- Automated, exit 2 guard failure (e.g. `patched.needs.return_value = (False, "error: boom")`):
  `LLM rebase failed: …` at OUTPUT and **no** ERROR record from `mcp_coder.workflows.rebase`.
- Interactive exit 2 guard failure: still logged at ERROR (existing behaviour, add if missing).
- Interactive force-push rejection: `Aborted: force-push rejected; pre-rebase state restored`
  (existing test in `test_workflow_safety_net.py` stays green).
- Conflict loop with two files: OUTPUT contains
  `Resolving 2 conflicted file(s) via LLM: a.py, b.py`.
- `test_workflow_regression.py:358`: expected result becomes
  `RebaseRunResult(0, "Force-pushed feature (with lease)")`.
