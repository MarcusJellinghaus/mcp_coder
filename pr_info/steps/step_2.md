# Step 2 — Split `tests/cli/commands/test_set_status.py` (18 tests)

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Do not touch any other step's
> files. Finish with all project checks passing, as one commit.

## Precondition
Collect-only on `tests/cli/commands/test_set_status.py` must report 18 tests before you edit
anything. If it reports a different number, write one line to `pr_info/.blocked.txt` and
stop.

## WHERE
- Modify `tests/cli/commands/test_set_status.py`.
- Create `tests/cli/commands/test_set_status_execute.py`. The precedent is
  `tests/cli/commands/test_set_status_from_status.py`, which holds its own copies of both
  fixtures.
- Add nothing to `tests/cli/commands/conftest.py` (626 lines).

## WHAT
| Destination | Top-level statements |
|-------------|----------------------|
| `test_set_status_execute.py` | `full_labels_config` fixture (**copied**, it also stays), `mock_issue_manager` fixture (**moved**; only `TestExecuteSetStatus` uses it), `class TestExecuteSetStatus` |
| `test_set_status.py` (stays) | `VALID_STATUS_LABELS`, `full_labels_config`, `class TestSetStatusHelpers`, `class TestComputeNewLabels`, `test_build_set_status_epilog_load_failure_returns_neutral_message` |

Fixture signatures, unchanged:
- `full_labels_config(labels_config_path: Path) -> dict[str, Any]`
- `mock_issue_manager() -> MagicMock`

## HOW
- The docstring of `test_set_status.py` loses one bullet, so the remaining text is:
  ```
  """Unit tests for set_status CLI command module.

  Tests cover:
  - Helper functions (status label validation, config loading)
  - Label computation logic (compute_new_labels)
  """
  ```
- Docstring of the new file: `"""Unit tests for the set_status CLI execute function (execute_set_status)."""`
- The comment `# Note: labels_config_path fixture is defined in tests/conftest.py` stays only
  in `test_set_status.py`.
- Imports: copy the full import block into the new file. Then run
  `run_ruff_fix(select=["F401"], target_directories=["tests/cli/commands"])` and the formatter.
- Under `tests/`, only the two files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
create the new file: docstring + copied imports + copy of full_labels_config
move mock_issue_manager and TestExecuteSetStatus into it
fix the docstring of test_set_status.py; ruff F401 fix + format
collect-only over the 2 files == 18, else write one line to pr_info/.blocked.txt and stop
run the project's checks on the changed test files
```

## DATA
- Test count after the step: `test_set_status.py` + `test_set_status_execute.py` = 18.
- Expected sizes: about 276 and 460 lines.
