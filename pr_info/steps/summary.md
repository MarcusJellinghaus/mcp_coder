# Summary — Issue #1690: split `src/mcp_coder/workflows/rebase.py` (706 lines)

Part of epic #1629 (split every file over 650 lines). **Pure move**: no logic change.
Rules: `.claude/knowledge_base/refactoring_principles.md`, `docs/processes-prompts/refactoring-guide.md`,
and the epic's "Cross-cutting: `move_symbol` output needs a fix-up" section.

## Architectural / design changes

`rebase.py` keeps the orchestrator (`run_rebase_workflow`, `RebaseRunResult`, `_end`) and the
git-state helpers it calls directly. Three cohesive helper groups move into sibling modules of
the same package; one renderer joins the existing check layer.

| Module | Concern | Symbols |
|--------|---------|---------|
| `workflows/rebase_guards.py` (new) | pre-rebase guards | `_STANDARD_BASES`, `_preflight`, `_resolve_base_branch`, `_check_pr_info_absent_on_base` |
| `workflows/rebase_conflicts.py` (new) | conflict scan + conflict prompt | `_has_conflict_markers`, `_show_stage`, `_CONFLICT_PROMPT_HEADER`, `_ABSENT_SIDE_NOTE`, `_STAGE_LABELS`, `_build_conflict_prompt` |
| `workflows/rebase_session.py` (new) | one resumable LLM turn + session storage | `_prompt_in_session` (own `logger`) |
| `workflows/rebase_checks.py` (existing) | check layer; now also renders `FailureKey` sets | `_format_failure_keys` |
| `workflows/rebase.py` (stays, ~495 lines) | orchestrator | `logger`, `_is_clean`, `_rebase_in_progress_or_none`, `_abort_rebase`, `_restore_note`, `_rebase_success_shape`, `_stage_all_and_continue`, `_MARKER_RETRY_PROMPT`, `_MAX_SAME_FILE_CONFLICTS`, `_MAX_FIX_ATTEMPTS`, `RebaseRunResult`, `_end`, `run_rebase_workflow` |

Dependency direction: `rebase.py` → each sibling (`from mcp_coder.workflows.rebase_x import name`).
The siblings import nothing from each other or from `rebase.py` (no cycles). No `.importlinter` /
`tach.toml` change: `mcp_coder.workflows` is one layer / one tach module.

Test seam unchanged: the `patched` fixture still replaces `_preflight`, `_resolve_base_branch`,
`_check_pr_info_absent_on_base`, `_build_conflict_prompt`, `_has_conflict_markers` and
`_prompt_in_session` as attributes of `rebase.py` — they stay reachable there because `rebase.py`
imports them by name. Tests that run a moved function for real patch its collaborators on the new
module instead.

## Conventions for every step

- Source moves: `mcp__mcp-tools-py__move_symbol` — dry run first, then the real run, **one call per
  destination** (all symbols of a group in one call).
- `move_symbol` fix-up (epic #1629): convert module-qualified call sites / type hints
  (`rebase_guards._preflight(...)`) back to plain names with `from mcp_coder.workflows.rebase_x import ...`;
  remove any import of `logger` or other names from `rebase` into a new module; absolute imports
  (package style); add a module docstring to each new file. Only `rebase_session.py` gets a logger.
- `move_symbol` lists but does **not** rewrite string patch targets, and does not see
  `monkeypatch.setattr(module, "name")` → retarget those by hand as each step lists.
- Unused imports left in `rebase.py` after a move: find them with `mcp__mcp-tools-py__run_ruff_check`
  (F401) and delete them; do not keep hand lists.
- Test moves: move whole classes / helpers verbatim (tool or hand); change only imports, patch
  target strings, `caplog` logger names and the docstring edits named in the step.
- Checks per step: `run_format_code`, `run_ruff_check`, `run_mypy_check`, pytest on
  `tests/workflows/rebase/` with the unit filter, then with `markers=["git_integration"]`.
- If a precondition fails or a check cannot be made to pass without a non-allowed edit:
  write one line to `pr_info/.blocked.txt` and stop.

## Files created / modified / deleted

```
src/mcp_coder/workflows/
  rebase.py                 modified (symbols removed, imports from siblings)
  rebase_checks.py          modified (+ _format_failure_keys)
  rebase_guards.py          created
  rebase_conflicts.py       created
  rebase_session.py         created
tests/workflows/rebase/
  conftest.py               modified (imports from rebase_guards; conflict-repo helpers;
                                      read_conflict_stage retarget)
  test_checks.py            modified (+ TestFormatFailureKeys)
  test_guards.py            modified (module object rebase -> rebase_guards; docstring names)
  test_workflow.py          modified (patch retargets + two added patches)
  test_git_helpers.py       modified (helpers -> conftest; two classes -> test_conflicts; docstring)
  test_prompt.py            modified (+ three rebase_prompt test classes)
  test_conflicts.py         created
  test_session.py           created
  test_llm_steps.py         deleted
```

No docs, `vulture_whitelist.py`, `.importlinter`, `tach.toml` or `.large-files-allowlist` changes.

## Steps (one commit each, tests green after each)

1. `_format_failure_keys` → `rebase_checks.py`; `TestFormatFailureKeys` → `test_checks.py`.
2. Guards → `rebase_guards.py`; `test_guards.py` module switch; `test_workflow.py` retargets; `conftest.py` imports.
3. Conflicts → `rebase_conflicts.py`; helpers → `conftest.py`; new `test_conflicts.py`.
4. Session → `rebase_session.py`; new `test_session.py`.
5. Remaining prompt tests → `test_prompt.py`; delete `test_llm_steps.py`; final verification.

## Acceptance (verified in step 5)

- `check_file_size(max_lines=650)` passes for all files listed above.
- Compact diff shows only moves, imports and the allowed edits.
- Same test count in `tests/workflows/rebase/` as on the base branch; `git_integration` markers kept.
- No `monkeypatch.setattr(rebase_module, …)` / `"mcp_coder.workflows.rebase.<name>"` target a name
  `rebase.py` no longer imports or defines.
- mypy, ruff, pytest (unit + `git_integration`), pylint, vulture, lint-imports, tach pass.
