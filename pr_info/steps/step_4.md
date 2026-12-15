# Step 4 — Section printers stop returning ok flags

Read `pr_info/steps/summary.md` first (section 1 of "Architectural / design changes"). Since step 3 the exit code
comes from the recording builder, so the `bool` results of the section printers are unused. This step removes them
and rewrites the tests that still check them. Output and exit codes do not change.

## LLM prompt

> Implement step 4 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_4.md`.
> Make `_print_project_section` and `_print_file_access_section` return `None` and `_format_tools_exposed_section`
> return its rows only; rewrite the tests listed below to check a `RecordingSectionBuilder` instead of the returned
> flag. Row helpers keep their `bool`. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify_sections.py` — `_print_project_section` returns `None`
- `src/mcp_coder/cli/commands/verify_file_access_section.py` — `_print_file_access_section` returns `None`
- `src/mcp_coder/cli/commands/verify_formatting.py` — `_format_tools_exposed_section` returns rows only
- `src/mcp_coder/cli/commands/verify.py` — `tools_rows = _format_tools_exposed_section(...)`
- Tests: the table below

## WHAT

```python
def _print_project_section(project_dir, symbols, out, claude_env=([], [])) -> None: ...
def _print_file_access_section(project_dir, mcp_config_path, env_vars, symbols, out) -> None: ...
def _format_tools_exposed_section(system_message, symbols) -> list[Line]: ...
```

## HOW

- Drop the local `ok` aggregation in `_print_project_section` / `_print_file_access_section` and the `ok` part of
  `_format_tools_exposed_section`'s return; docstrings' `Returns:` sections follow.
- `tests/cli/commands/conftest.py::_mock_print_project_section`: its side effect returns `None`.

## Tests that depend on the removed return values (rewrite in this step)

Rule: a check on the returned flag becomes a check on a `RecordingSectionBuilder` passed as `out`:
`ok = f(..., out)` / `f(...) is False` → `out = RecordingSectionBuilder(); f(..., out)`, then
`assert out.failed` (was `False`) or `assert not out.failed` (was `True`).

| File | Today | After |
|---|---|---|
| `test_verify_project_section.py` (direct calls, e.g. lines 50, 315, 373) | `ok = _print_project_section(...)` / `... is False` | recording builder, `out.failed` |
| `test_verify_project_keys.py` (`ok_good` / `ok_bad`, ~line 309) | `ok_x = _print_project_section(...)` | two recording builders; `not good_out.failed`, `bad_out.failed` |
| `test_verify_setup.py` (~line 485) | `_print_project_section(...) is False` | recording builder, `out.failed` |
| `test_verify_sections.py` (~line 217) | `ok = _print_project_section(...)` | recording builder, `out.failed` / `not out.failed` |
| `tests/utils/test_no_toolkit_error.py` (~line 90) | `_print_project_section(...) is False` | recording builder, `out.failed` |
| `test_verify_file_access_section.py` (~line 191) | `ok = verify_file_access_section._print_file_access_section(...)` | recording builder, `out.failed` / `not out.failed` |
| `test_verify_tools_exposed.py`, `test_verify_format_mcp_section.py` (~lines 405, 425, 442), `test_verify_label_map.py` (~line 24) | `lines, ok = _format_tools_exposed_section(...)` | `lines = _format_tools_exposed_section(...)`; an `ok is False` assertion becomes `any(isinstance(l, Row) and l.marker == STATUS_SYMBOLS["failure"] for l in lines)`, `ok is None` / `True` its negation |

(`test_project_result_drives_exit_code` was already rewritten in step 3.)

Row helpers (`toolkit_rows`, `setup_rows`, `_format_code_row`, …) keep their `bool`; their tests are unchanged.

## ALGORITHM / DATA

None (return values removed).

## Tests

- The rewritten tests pass; test count unchanged.
