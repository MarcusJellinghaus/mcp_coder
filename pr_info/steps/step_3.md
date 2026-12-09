# Step 3 — conflict scan + conflict prompt → `rebase_conflicts.py` (new)

## LLM prompt

> Read `pr_info/steps/summary.md` (conventions apply), then implement this step
> (`pr_info/steps/step_3.md`). Pure move: change nothing inside moved code. Produce exactly one
> commit.

## WHERE

- `src/mcp_coder/workflows/rebase.py` — source
- `src/mcp_coder/workflows/rebase_conflicts.py` — **new**
- `tests/workflows/rebase/conftest.py` — receives the conflict-repo helpers; `read_conflict_stage` retarget
- `tests/workflows/rebase/test_git_helpers.py` — loses two classes and the helpers
- `tests/workflows/rebase/test_llm_steps.py` — loses `TestBuildConflictPrompt`, `_ABSENT_NOTE`
- `tests/workflows/rebase/test_conflicts.py` — **new**

## WHAT

Moved unchanged, in **one** `move_symbol` call (`_build_conflict_prompt` needs `_show_stage` and
the constants; a later back-import into `rebase.py` would be a cycle):

```python
def _has_conflict_markers(project_dir: Path, file: str) -> bool: ...
def _show_stage(project_dir: Path, stage: int, file: str) -> str | None: ...
_CONFLICT_PROMPT_HEADER = "Rebase Conflict Resolution"
_ABSENT_SIDE_NOTE = "(absent — file does not exist on this side)"
_STAGE_LABELS: tuple[tuple[int, str], ...] = (...)   # with its "# Stage labels mirror ..." comment
def _build_conflict_prompt(project_dir: Path, files: list[str]) -> str: ...
```

`_MARKER_RETRY_PROMPT` stays in `rebase.py`.

Test-side moves (verbatim):

| What | From | To |
|------|------|----|
| `_ANCESTOR`, `_BASE_VERSION`, `_FEATURE_VERSION`, `_write_and_commit`, `_start_conflicted_rebase` | `test_git_helpers.py` | `conftest.py` |
| `TestShowStage` (keeps `@pytest.mark.git_integration`), `TestHasConflictMarkers` | `test_git_helpers.py` | `test_conflicts.py` |
| `_ABSENT_NOTE`, `TestBuildConflictPrompt` | `test_llm_steps.py` | `test_conflicts.py` |

## HOW

### Tests first

1. `conftest.py`: append the five helpers under a `# --- Conflict-repo helpers (test_git_helpers.py, test_conflicts.py) ---`
   comment; add the imports they need (`Any` from `typing`; `checkout_branch`, `create_branch`,
   `rebase_start` from `mcp_coder.mcp_workspace_git`). Add
   `from mcp_coder.workflows import rebase_conflicts as conflicts_module` and change
   `monkeypatch.setattr(rebase_module, "read_conflict_stage", read_stage)` to `conflicts_module`.
2. `test_git_helpers.py`: delete the moved helpers and the `# --- Conflict-helper test support ---`
   comment (nothing left under it); import `_start_conflicted_rebase` from
   `tests.workflows.rebase.conftest` (like `test_guards.py` imports `setup_git_config`); drop imports
   now unused (`checkout_branch`, `create_branch`, `rebase_start`, `_has_conflict_markers`,
   `_show_stage`). Module docstring: delete the `_show_stage` mention and the clause
   "the pure text helper ``_has_conflict_markers`` gets plain unit tests" — nothing else.
3. `test_conflicts.py` (new): module docstring (e.g. "Tests for the conflict scan and conflict
   prompt in ``workflows/rebase_conflicts.py``."); imports: `Path`, `Any`, `patch`, `pytest`,
   `_BASE_VERSION` and `_start_conflicted_rebase` from `tests.workflows.rebase.conftest`,
   `_build_conflict_prompt`, `_has_conflict_markers`, `_show_stage` from
   `mcp_coder.workflows.rebase_conflicts`. Classes in order: `TestHasConflictMarkers`,
   `TestShowStage`, `TestBuildConflictPrompt`. Retarget the 3× `"mcp_coder.workflows.rebase._show_stage"`
   to `"mcp_coder.workflows.rebase_conflicts._show_stage"`.
4. `test_llm_steps.py`: remove `_build_conflict_prompt` from its imports and `_show_stage` from its
   module docstring (name only).

### Source

5. `move_symbol(source_file="src/mcp_coder/workflows/rebase.py", symbol_names=["_has_conflict_markers",
   "_show_stage", "_CONFLICT_PROMPT_HEADER", "_ABSENT_SIDE_NOTE", "_STAGE_LABELS",
   "_build_conflict_prompt"], dest_file="src/mcp_coder/workflows/rebase_conflicts.py", dry_run=True)`,
   review, then run.
6. Fix-up:
   - `rebase.py`: `from mcp_coder.workflows.rebase_conflicts import (_build_conflict_prompt, _has_conflict_markers)`;
     unqualified call sites. `_MARKER_RETRY_PROMPT` and the `# --- Conflict handling ---` /
     `# --- LLM steps ---` comments stay (they still have code under them).
   - `rebase_conflicts.py`: module docstring (e.g. "Conflict scan and conflict-resolution prompt for
     the ``mcp-coder rebase`` workflow."); imports `Path`, `PROMPTS_FILE_PATH`, `read_conflict_stage`,
     `get_prompt`; no logger; no import from `rebase`. The `_STAGE_LABELS` comment is present.
   - Delete imports in `rebase.py` ruff reports unused.

## ALGORITHM

None — pure move.

## DATA

Unchanged.

## Checks / commit

- `run_format_code`, `run_ruff_check`, `run_mypy_check`.
- pytest, unit filter, `extra_args=["tests/workflows/rebase"]`; then `markers=["git_integration"]`
  (`TestShowStage` and most of `test_git_helpers.py`).
- If a moved test cannot pass with import / patch-target edits only: write one line to
  `pr_info/.blocked.txt` and stop.
- Commit: `refactor(rebase): move conflict helpers to rebase_conflicts (#1690)`.
