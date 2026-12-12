# Step 4 — Split `tests/utils/test_folder_deletion.py` (34 tests)

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Do not touch any other step's
> files. Finish with all project checks passing, as one commit.

## Precondition
Collect-only on `tests/utils/test_folder_deletion.py` must report 34 tests before you edit
anything. If it reports a different number, write one line to `pr_info/.blocked.txt` and
stop.

## WHERE
- Modify `tests/utils/test_folder_deletion.py`.
- Create `tests/utils/test_folder_deletion_staging.py`.
- Create `tests/utils/test_folder_deletion_helpers.py`.

## WHAT
| Destination | Top-level statements |
|-------------|----------------------|
| `test_folder_deletion_staging.py` | `class TestMoveToStaging`, `class TestCleanupStaging` |
| `test_folder_deletion_helpers.py` | `class TestHelperFunctions` |
| `test_folder_deletion.py` (stays) | `class TestSafeDeleteFolder` |

The file has no module-level fixtures, constants or helpers. Monkeypatch targets are strings
such as `"mcp_coder.utils.folder_deletion._move_to_staging"`. They point at `src` and do not
change.

## HOW
- New module docstrings:
  - `test_folder_deletion_staging.py`: `"""Tests for the staging helpers of folder deletion (_move_to_staging, _cleanup_staging)."""`
  - `test_folder_deletion_helpers.py`: `"""Tests for the internal helper functions of folder deletion."""`
- The docstring of `test_folder_deletion.py` stays as it is.
- Imports: copy the full import block into both new files. Then run
  `run_ruff_fix(select=["F401"], target_directories=["tests/utils"])` and the formatter.
- Under `tests/`, only the three files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
create the two new files: docstring + copied import block
cut the listed classes from test_folder_deletion.py, paste them into their destinations
ruff F401 fix + format
collect-only over the 3 files == 34, else write one line to pr_info/.blocked.txt and stop
run the project's checks on the changed test files
```

## DATA
- Test count after the step: `test_folder_deletion.py` + `test_folder_deletion_staging.py` +
  `test_folder_deletion_helpers.py` = 34.
- Expected sizes: about 345, 200 and 250 lines.
