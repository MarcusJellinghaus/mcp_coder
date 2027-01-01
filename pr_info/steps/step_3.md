# Step 3: Remove the status table

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`, then implement step 3.
> Adapt the tests first, then the source. Do not edit `pyproject.toml`: `tabulate` and
> `types-tabulate` are already removed there.

## TESTS (first)
- `test_status_rows.py`: expect `-> Delete`; drop `TestRepoFilter` and the `repo_filter`
  argument of `_rows()`.
- Delete `test_next_action.py` and
  `test_status_display_{assessment_consumer,branch_indicators,closed_prefix,delete_actions,scenario,zombie}.py`.
- `test_status_display.py`: delete the `check_folder_dirty`, `get_next_action` and
  `display_status_table` tests; keep the staleness, closed-issue and `ACTION_DISPLAY` ones.
- `test_status_untrusted.py`: delete `TestDisplayUntrustedMarker`.
- `test_closed_issues_integration.py`: delete the `display_status_table` tests.
- `conftest.py`: delete `mock_status_checks` / `_build_assessment` if now unused.
- `test_folder_git_status.py`, `tests/hub/core/test_publish.py`: adapt references.

All under `tests/workflows/vscodeclaude/` unless stated. Slow / integration: none.

## WHERE / WHAT
- `wf/status.py`: delete `display_status_table` (with its plain column formatting, the
  stand-in for `tabulate`), `get_next_action`, `check_folder_dirty` and the
  `load_to_be_deleted` import. New signature:
  ```python
  def status_rows(sessions, assessments, eligible_issues, issues_without_branch,
                  untrusted_keys, to_be_deleted) -> list[StatusRow]
  ```
- `ACTION_DISPLAY[SessionAction.DELETE] = "-> Delete"`.
- `wf/__init__.py`: drop the three exports.
- `hub/core/publish.py`: drop `repo_filter=None` from the `status_rows` call.

## HOW / ALGORITHM / DATA
`StatusRow` is unchanged.
