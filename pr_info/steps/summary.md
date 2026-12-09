# Summary — Issue #1687: split `src/mcp_coder/workflows/create_pr/core.py` (728 lines)

Part of epic #1629. Pure move: follow `.claude/knowledge_base/refactoring_principles.md`
and `docs/processes-prompts/refactoring-guide.md`. Goal: every touched file well below 650 lines.

## Architectural / design changes

`core.py` mixes two kinds of code:

- **Self-contained step functions**: repository cleanup, PR summary and prerequisites.
- **Orchestration**: `run_create_pr_workflow` and its private helpers.

The step functions move into one module each. The orchestration stays in `core.py`, so these keep working:

- the CLI import of `run_create_pr_workflow`;
- every `mcp_coder.workflows.create_pr.core.<name>` patch target in the orchestration tests.

```
create_pr/
  __init__.py        unchanged (re-exports run_create_pr_workflow from core)
  helpers.py         unchanged (PR_CREATION_LABEL, parse_pr_summary, ensure_closing_reference, ...)
  pre_creation.py    unchanged
  post_creation.py   unchanged
  cleanup.py         NEW  delete_pr_info_directory, clean_profiler_output, cleanup_repository
  summary.py         NEW  generate_pr_summary            (@log_phase("pr_summary"))
  prerequisites.py   NEW  check_prerequisites            (@log_phase("prerequisites"))
  core.py            KEPT logger, create_pull_request, validate_branch_issue_linkage,
                          _handle_create_pr_failure alias, _add_pr_assignee_best_effort,
                          _cleanup_commit_push, _resolve_issue_from_pr, run_create_pr_workflow
```

Dependency direction:

- `core` → `cleanup` / `summary` / `prerequisites` → `helpers` + shared packages.
- The new modules never import `create_pr.core`, which would be a cycle. `pre_creation.py` already follows this rule.

Design rules:

- `core.py` binds the three moved names with plain `from mcp_coder.workflows.create_pr.<mod> import <name>` lines. Code that stays in `core` looks them up in its own namespace, so the orchestration tests' `core.check_prerequisites`, `core.generate_pr_summary` and `core.cleanup_repository` patches keep working.
- `core.py` keeps the `parse_pr_summary as parse_pr_summary` and `ensure_closing_reference as ensure_closing_reference` re-exports. `test_parsing.py` and `test_create_pr_integration.py` import both from `core`.
- Imports are absolute (`from mcp_coder.…`), like every module in `create_pr/`.
- The `@log_phase(...)` decorators travel with `check_prerequisites` and `generate_pr_summary`. The cleanup trio has no decorator.
- The moved code's logger names change to its new module. Nothing filters on the old names.
- No `.importlinter` or `tach.toml` change: no contract names `workflows.create_pr`, and tach treats `mcp_coder.workflows` as one module. No `vulture_whitelist.py` change.

Tests mirror the new modules:

| Test file | Content |
|---|---|
| `test_cleanup.py` | ← `test_file_operations.py` (renamed) + `TestCleanupRepository` from `test_repository.py` |
| `test_summary.py` | ← `test_generation.py` (renamed) |
| `test_prerequisites.py` | stays, already mirrors `prerequisites.py` |
| `test_repository.py` | keeps `TestCreatePullRequest` (tests `core.create_pull_request`) |
| `test_phase_lines.py` | stays (one phase-lines file per workflow package), with `_PREREQ` / `_SUMMARY` constants for the moved functions |
| `tests/workflows/test_create_pr_integration.py` | stays; imports and two patch targets follow the moved functions |

Extra allowed edits named by the issue:

- the test file renames;
- the `core.py` docstring trim;
- removing the `# Note: PROMPTS_FILE_PATH imported from constants` comment;
- re-measuring the `create_pr/core.py:<line>` references in two `docs/hub/data-inventory/*.md` files.

## Files created / modified

Created:
- `src/mcp_coder/workflows/create_pr/cleanup.py`
- `src/mcp_coder/workflows/create_pr/summary.py`
- `src/mcp_coder/workflows/create_pr/prerequisites.py`

Renamed:
- `tests/workflows/create_pr/test_file_operations.py` → `tests/workflows/create_pr/test_cleanup.py`
- `tests/workflows/create_pr/test_generation.py` → `tests/workflows/create_pr/test_summary.py`

Modified:
- `src/mcp_coder/workflows/create_pr/core.py`
- `tests/workflows/create_pr/test_cleanup.py` (gains `TestCleanupRepository`, patch targets)
- `tests/workflows/create_pr/test_repository.py` (loses `TestCleanupRepository`)
- `tests/workflows/create_pr/test_summary.py` (patch targets, import)
- `tests/workflows/create_pr/test_prerequisites.py` (patch targets, import)
- `tests/workflows/create_pr/test_phase_lines.py` (constants, imports, patch targets of two tests)
- `tests/workflows/test_create_pr_integration.py` (function-local imports, two patch targets)
- `docs/hub/data-inventory/issue.md`, `docs/hub/data-inventory/repo.md` (line numbers)

Not touched:
- `conftest.py`
- the orchestration tests: `test_workflow*.py`, `test_failure_handling.py`, `test_resume.py`, `test_output_lines.py`, `test_parsing.py`, `test_post_creation.py`, `test_pre_creation.py`
- `__init__.py`, `helpers.py`, `pre_creation.py`, `post_creation.py`

## Steps

1. `step_1.md`: test-only reorganisation. Rename the two test files and move `TestCleanupRepository` into `test_cleanup.py`. Green before and after, with no source change.
2. `step_2.md`: source move into `cleanup.py` / `summary.py` / `prerequisites.py`, all patch-target updates, the allowed `core.py` edits and the docs line numbers. This must be one step, because nothing is green between moving the source and retargeting the patches.

Step 2 depends on Step 1 being committed (see the precondition in `step_2.md`). They are separate commits. Step 1 comes first, so every patch string is edited once, in its final file.
