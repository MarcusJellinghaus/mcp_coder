# Step 18 — Convert project, file-access and unit tests to injected callables

Read `pr_info/steps/summary.md` first (design changes 3 and 4, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 18 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_18.md`.
> Convert the listed tests: helpers get their callable passed explicitly (`verify_toolkit=`, `diagnose=`,
> `verify_file_access=`, `lookup=`, `package_version=`, `load_config=`, `prompt_llm=`); end-to-end cases use
> `run_verify(fake_probes(...))`; project files come from `tmp_path`. No test may patch a name inside a
> `mcp_coder.cli.commands.verify*` module afterwards. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_project_section.py`, `test_verify_project_keys.py`, `test_verify_render.py`,
  `test_verify_toolkit_rows.py`, `test_verify_check_type_hints.py`, `test_verify_setup.py`
- `tests/cli/commands/test_verify_sections.py` (`version` patches → `package_version=`)
- `tests/cli/commands/test_verify_file_access_section.py` (incl. any `patch.object` / `monkeypatch.setattr` on
  `verify_file_access_section` / `verify_sections`)
- `tests/cli/commands/test_verify_mcp_edit_smoke.py` (unit cases: `get_file_access` patches → real
  `.gitignore` / `.mcp-file-access` files in `tmp_path`; `prompt_llm=` passed)
- `tests/cli/commands/conftest.py::toolkit_with_ruff` → a `verify_toolkit` fake callable instead of the patch
- `tests/utils/test_no_toolkit_error.py`
- `tests/integration/test_verify_llm_integration.py` → `dataclasses.replace(verify._real_probes(), verify_jenkins=…, verify_config=…)`
  through `run_verify`

## Recipe

| Today | After |
|---|---|
| `patch("…verify_toolkit_rows.verify_toolkit", f)` | `toolkit_rows(..., verify_toolkit=f)` / `_print_project_section(..., verify_toolkit=f, diagnose_setup=…)` |
| `setup_rows(...)` relying on module lookup | `setup_rows(..., diagnose=diagnose_setup)` (real function; patches on `mcp_coder.install.setup_state.*` are outside the package and stay) |
| `patch("…verify_file_access_section.verify_file_access" / "._lookup_reference_projects")` | `verify_file_access=` / `lookup=` arguments, or probes in `run_verify` |
| `patch("…verify_sections.version")` | `_print_environment_section(out, package_version=f)` |
| `patch("…verify_mcp_edit_smoke.get_file_access")` | `.gitignore` hiding `.scratch/` (HIDDEN) or `.mcp-file-access` with a read-only rule (READ_ONLY) in `tmp_path` |
| `patch(f"{_VERIFY}._print_project_section")` (opt-outs in tests) | real PROJECT section on `tmp_path`: a module- or class-level no-op fixture named `_mock_print_project_section` overrides the autouse one until step 19 removes both; a failing PROJECT case writes the failing config file |

If a HIDDEN / READ_ONLY case cannot be reproduced with real files in `tmp_path`, write one line to
`pr_info/.blocked.txt` and stop.

## HOW

- Direct callers pass the callable even where the `None` default would still work, so step 19 can remove the defaults.
- The root `tests/conftest.py` toolkit patch stays until step 19.

## ALGORITHM

None (mechanical conversion).

## DATA

None.

## Tests

- Test count per file unchanged.
- A search for string literals starting `mcp_coder.cli.commands.verify` in `tests/` finds only the autouse fixtures
  in `tests/cli/commands/conftest.py` and the root `tests/conftest.py` entry (removed in step 19).
