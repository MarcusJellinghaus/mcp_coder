# Summary — #1774: split six large test files (tests only)

Part of epic #1629. Six test files are 661–741 lines. Each is split into parallel-named
sibling files so that every file is well below 650 lines. Tests only: no file under `src/`
changes.

Rules: `.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`. This is a **pure move** of whole top-level
statements (classes, functions, constants, fixtures), done by hand rather than with
`move_symbol`, because no file imports these test files.

## Architectural / design changes

- **No production code changes.** Behaviour, the import-linter / tach layers and
  `.large-files-allowlist` are untouched.
- **Test layout:** each oversized test module becomes a namespace of sibling files,
  `test_<module>.py` plus `test_<module>_<concern>.py`, each named after the area it covers.
  This follows the existing precedent (`test_set_status_from_status.py`,
  `test_label_config_flow.py`, `test_init_toolkit.py`, …).
- **One shared helper moves:** `_session` (a `requests.Session` double keyed by URL) moves
  from `test_diagnostics.py` to `tests/jenkins_operations/conftest.py`. Both diagnostics files
  import it, together with `BASE_URL` and `_response`, from `.conftest`, as the
  `test_client_*` files already do. The local, byte-identical copies of `BASE_URL`,
  `FIXTURE_ERROR` and `_response` in `test_diagnostics.py` are dropped.
- **Duplicated on purpose:** `full_labels_config` (fixture) and `MALFORMED_TOML` (a one-line
  constant) are copied, not shared, because `tests/cli/commands/conftest.py` is already 626
  lines.
- No autouse fixtures, `pytestmark` or module-level marks exist in the six files. Each new file
  sits in the same folder as its original, so folder-level conftest autouse fixtures still
  apply.

## Method used in every step (KISS)

1. Create each new file as follows:
   - a one-line module docstring;
   - a copy of the original file's full import block, with the original's name list in its
     `from mcp_coder... import (...)` statements;
   - the moved statements, copied verbatim in their original order.
2. Delete the moved statements from the original.
3. Remove the imports that became unused with
   `mcp__mcp-tools-py__run_ruff_fix(select=["F401"], target_directories=[<the step's folder>])`,
   then run `mcp__mcp-tools-py__run_format_code`.
   - Analytical: ruff treats F401 as a safe fix outside `__init__.py`. If ruff does not
     apply it, remove the imports it reports by hand.
   - Under `tests/`, `git status` must show only the step's files changed. Changes under
     `pr_info/` (e.g. `TASK_TRACKER.md`) are ignored by this check.
4. Change an original module docstring only where it becomes wrong. Only one bullet in
   `test_set_status.py` does.
5. Verify the test count. Collect-only over the original plus its new files must equal the
   original count, taken on 2026-12-12 (total 308):

   | Original | Tests |
   |----------|------:|
   | `tests/cli/commands/test_init.py` | 31 |
   | `tests/cli/commands/test_set_status.py` | 18 |
   | `tests/config/test_label_config.py` | 76 |
   | `tests/utils/test_folder_deletion.py` | 34 |
   | `tests/utils/test_pyproject_config.py` | 94 |
   | `tests/jenkins_operations/test_diagnostics.py` | 55 |

   Collect-only call:
   `run_pytest_check(extra_args=["-o", "addopts=", "--collect-only", "-qq", <files>])`.

TDD does not apply: no behaviour is added. The "test" of each step is that the moved tests are
collected in full (the count above) and still pass.

## Files

### Created (9)
| File | Receives (from) |
|------|-----------------|
| `tests/cli/commands/test_init_deploy_skills.py` | `TestFindClaudeSourceDir`, `TestHasAllSubdirs`, `TestDeploySkills` (`test_init.py`) |
| `tests/cli/commands/test_init_build_py.py` | `_load_setup_module`, `TestBuildPyWithSkills` (`test_init.py`) |
| `tests/cli/commands/test_set_status_execute.py` | `full_labels_config` (copy), `mock_issue_manager`, `TestExecuteSetStatus` (`test_set_status.py`) |
| `tests/config/test_label_config_bundled.py` | bundled `labels.json` content tests + constants, `test_only_pr_created_has_bots_follow_up` (`test_label_config.py`) |
| `tests/config/test_label_config_ignore.py` | `TestGetIgnoreLabelNames`, `TestBundledIgnoreLabels`, `_SPEC_CONFIG`, `TestIgnoreLabelSpecs` (`test_label_config.py`) |
| `tests/utils/test_folder_deletion_staging.py` | `TestMoveToStaging`, `TestCleanupStaging` (`test_folder_deletion.py`) |
| `tests/utils/test_folder_deletion_helpers.py` | `TestHelperFunctions` (`test_folder_deletion.py`) |
| `tests/utils/test_pyproject_config_install.py` | `MALFORMED_TOML` (copy), install-config classes + their constants (`test_pyproject_config.py`) |
| `tests/jenkins_operations/test_diagnostics_404.py` | `TestDiagnose404`, `TestDiagnoseBuild404`, `TestDiagnoseArtifact404` (`test_diagnostics.py`) |

### Modified
- `tests/cli/commands/test_init.py`
- `tests/cli/commands/test_set_status.py`
- `tests/config/test_label_config.py`
- `tests/utils/test_folder_deletion.py`
- `tests/utils/test_pyproject_config.py`
- `tests/jenkins_operations/test_diagnostics.py`
- `tests/jenkins_operations/conftest.py`: gains `_session` and its imports.
- `tests/jenkins_operations/test_client_artifacts.py`: in the module docstring, the file name
  `test_diagnostics.py` becomes `test_diagnostics_404.py`.

### Not touched
`src/`, `tests/cli/commands/conftest.py` (626 lines; nothing is added to it),
`vulture_whitelist.py` (its `access_denied_html` comment stays valid because the fixture stays
in `test_diagnostics.py`), `.importlinter`, `tach.toml`, `.large-files-allowlist`.

## Steps
1. `step_1.md`: split `test_init.py`
2. `step_2.md`: split `test_set_status.py`
3. `step_3.md`: split `test_label_config.py`
4. `step_4.md`: split `test_folder_deletion.py`
5. `step_5.md`: split `test_pyproject_config.py`
6. `step_6.md`: split `test_diagnostics.py`, then the issue's final acceptance checks

Each step is one commit and leaves all checks passing. The steps are independent of each other.
