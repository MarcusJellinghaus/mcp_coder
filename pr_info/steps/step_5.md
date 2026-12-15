# Step 5: Import contract, docs, whitelist and stale comments

See `pr_info/steps/summary.md` for the overall design. Step 4 switched `core.py` to the
script; this step records that in the import contract and the docs and removes names that
step 4 made stale. No behaviour change.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
> Add `mcp_coder.workflows.implement.core` to the `workflow_scripts` import contract, update
> the docs listed below, clean the stale `vulture_whitelist.py` entries, and fix the stale
> comment in `review/handoff.py` and the `TrackerPrepError` docstring. Change names and text
> only; no code logic changes.

## WHERE

- `.importlinter` (`workflow_scripts.source_modules` += `mcp_coder.workflows.implement.core`)
- `docs/architecture/workflows.md`:
  - line 7: name `implement` next to `create_plan` as a workflow built this way, instead of
    saying the others still report their own failures (the remaining unconverted workflows
    still link to "Known gaps");
  - remove the `implement:` "Known gaps" bullet;
  - change "Different end lines: `implement`, `fix_conflict`" to `fix_conflict` only;
  - "Rule of two" paragraph (line 81): name `implement` as a current user of
    `workflow_steps.commit.require_formatter_config` next to `create_plan`; only `fix_ci` still
    "takes it over when converted".
- `docs/hub/data-inventory/repo.md` (cite `implement/definition.py` for `get_repo_flag`)
- `vulture_whitelist.py` (`_stub_head_sha` comment → steps' `get_latest_commit_sha`;
  `_.caught_exception` comment no longer names implement's closure; drop `_.mock_step_progress`
  / `_.mock_finalisation` if the tests no longer have those parameters)
- `src/mcp_coder/workflows/review/handoff.py:124` (comment "Mirrors `implement/core.py`" →
  name the runtime / implement definition)
- `src/mcp_coder/workflows/implement/task_tracker_prep.py` (`TrackerPrepError` docstring:
  "Failure reason of the workflow abort" instead of "passed to the workflow's `fail`")

## HOW

- Import contract: no test needed; `run_lint_imports_check` is the test.
- Whitelist: run `run_vulture_check` after the edits; remove only entries that are no longer
  needed, keep every entry that is still used.

## Done when (quality-check gate)

- `run_lint_imports_check` passes with `implement.core` listed in `workflow_scripts`.
- `run_vulture_check` reports nothing new.
- mypy, ruff and all unit tests pass.
