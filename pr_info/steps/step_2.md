# Step 2 (move, part 2a) — `workflow_steps/rebase.py` becomes the package `workflow_steps/rebase/` (pure move)

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_2.md`) only. This is a pure move under
> `.claude/knowledge_base/refactoring_principles.md`: only moves, imports, patch
> targets, test-file renames and stale names in comments / docstrings. No logic
> change. One commit.

## Goal

The git-only module `workflow_steps/rebase.py` becomes `workflow_steps/rebase/git_only.py`
inside a new package whose `__init__.py` re-exports its public names. Its tests move to
`tests/workflow_steps/rebase/` under names that mirror `git_only.py`. The eight
`workflows/rebase*.py` modules stay where they are until step 3 (part 2b).

## WHERE — source

| From | To |
|---|---|
| `workflow_steps/rebase.py` | `workflow_steps/rebase/git_only.py` (use `move_file`, i.e. `git mv`) |
| — | `workflow_steps/rebase/__init__.py` (new) |

Move `workflow_steps/rebase.py` first, then create the package `__init__.py`.

## WHERE — tests (move + rename to mirror `git_only.py`)

| From | To |
|---|---|
| `tests/workflow_steps/test_rebase.py` | `tests/workflow_steps/rebase/test_git_only.py` |
| `tests/workflow_steps/test_rebase_branch_moved.py` | `tests/workflow_steps/rebase/test_git_only_branch_moved.py` |
| `tests/workflow_steps/test_rebase_guards.py` | `tests/workflow_steps/rebase/test_git_only_guards.py` |
| `tests/workflow_steps/test_rebase_line_endings.py` | `tests/workflow_steps/rebase/test_git_only_line_endings.py` |
| `tests/workflow_steps/test_rebase_outcome_flags.py` | `tests/workflow_steps/rebase/test_git_only_outcome_flags.py` |
| `tests/workflow_steps/test_rebase_outcome_text.py` | `tests/workflow_steps/rebase/test_git_only_outcome_text.py` |
| `tests/workflow_steps/test_rebase_poll_mergeable.py` | `tests/workflow_steps/rebase/test_git_only_poll_mergeable.py` |
| `tests/workflow_steps/test_rebase_or_reset.py` (step 1) | `tests/workflow_steps/rebase/test_git_only_or_reset.py` |
| — | `tests/workflow_steps/rebase/__init__.py` (new, empty package file) |

`tests/workflow_steps/test_phase_lines_rebase_merge.py` stays where it is (it tests
`rebase` and `merge` together).

## WHAT — `workflow_steps/rebase/__init__.py`

Docstring + re-exports only, with `__all__`:

```python
from .git_only import (
    BRANCH_MOVED_NEXT_STEP, BRANCH_MOVED_REASON, PLAIN_REASONS, WARN_REASONS,
    LlmRebaseStats, RebaseOutcome, RebaseReason,
    attempt_rebase_and_push, comment_reason, plain_reason, poll_mergeable_state,
    rebase_and_push_or_reset, rebase_outcome_line,
)
```

Step 3 (part 2b) adds the engine, fallback and permissions exports.

## HOW — production imports

- Existing `from mcp_coder.workflow_steps.rebase import <public>` lines (implement,
  create_pr, fix_conflict, review, merge, merge_pr, `workflows/rebase_automated.py`)
  stay as they are.
- `workflows/rebase.py` imports `_check_branch_not_moved`, `_reset_hard` and
  `BranchCheck` (not re-exported) from `mcp_coder.workflow_steps.rebase.git_only`
  for now; `LlmRebaseStats` stays on the package import. Temporary: in step 3 the
  engine moves into the package and these become relative `.git_only` imports.
- `.importlinter` and `tach.toml` need no change.

## Tests — patch targets (part 2a)

Every patch of `mcp_coder.workflow_steps.rebase.<name>` — private, shim **and public**
names (e.g. `attempt_rebase_and_push`, `rebase_outcome_line`) — becomes
`mcp_coder.workflow_steps.rebase.git_only.<name>`. A public name patched through the
package resolves but replaces nothing (`git_only` looks up its own global), so none may
stay. This covers literal strings, module constants and module objects:

- Moved git-only tests (table above): `_MODULE = "mcp_coder.workflow_steps.rebase"` and
  the literal `@patch("mcp_coder.workflow_steps.rebase.…")` strings; `from
  mcp_coder.workflow_steps import rebase as rebase_module` → `… import git_only as
  rebase_module`.
- `tests/workflow_steps/test_phase_lines_rebase_merge.py`: `_REBASE`.
- `tests/workflows/implement/test_core_rebase.py`: `_MODULE` and the literal strings.
- `tests/workflows/fix_conflict/test_core.py`: `_REBASE_MODULE`;
  `tests/workflows/fix_conflict/test_output_lines.py`: `_STEP`.
- `tests/workflows/rebase/conftest.py` and `tests/workflows/rebase/test_rebase_automated.py`:
  `rebase_step_module` → `from mcp_coder.workflow_steps.rebase import git_only as rebase_step_module`.
- Files where step 1 patches the real helper's collaborators
  (`mcp_coder.workflow_steps.rebase.attempt_rebase_and_push`, `…get_latest_commit_sha`,
  `…_reset_hard`): `tests/workflows/create_pr/test_output_lines.py`,
  `tests/workflows/create_pr/test_post_creation.py`,
  `tests/workflows/create_pr/test_pre_creation.py`,
  `tests/workflows/create_pr/test_phase_lines.py`,
  `tests/workflows/create_pr/test_workflow.py`,
  `tests/workflow_steps/test_merge.py`, `tests/workflow_steps/test_merge_alerts.py`,
  `tests/workflow_steps/test_merge_reasons.py`, `tests/workflow_steps/test_merge_repo_url.py`.
  Grep each for `workflow_steps.rebase.` after the edit.
- Test imports of private or not re-exported names (e.g. `_uncommitted_tracked_files`,
  `BranchCheck`, `_check_branch_not_moved`) come from `mcp_coder.workflow_steps.rebase.git_only`.
- Patches of a caller's own import (`<caller>.rebase_and_push_or_reset`,
  `<caller>.poll_mergeable_state`, …) stay.

## Tests — caplog (part 2a)

No change: `caplog` filters on `"mcp_coder.workflow_steps.rebase"` (e.g.
`tests/workflows/rebase/test_git_helpers.py`, the step 1 create_pr / merge tests) still
capture the `…rebase.git_only` records (parent logger, probed in the issue). Record
filters written as `r.name == <module>.__name__` follow the module object.

## Other files

- `vulture_whitelist.py`: comments naming moved test paths (about lines 321 and 337):
  `workflow_steps/test_rebase.py` → `workflow_steps/rebase/test_git_only.py`,
  `workflow_steps/test_rebase_branch_moved.py` → `workflow_steps/rebase/test_git_only_branch_moved.py`.

## Verify (refactoring principles)

- Collected test count of the eight moved files equals the count before the move;
  the whole suite's count is unchanged. If it differs, write one line to
  `pr_info/.blocked.txt` and stop.
- `grep "workflow_steps.rebase\.[a-z_]*\""` in `tests/` finds no patch string that does
  not go through `…rebase.git_only.` (imports of public names from the package are fine).
- Compact diff shows only renames, imports, patch targets, comments.

## DATA

No data changes.
