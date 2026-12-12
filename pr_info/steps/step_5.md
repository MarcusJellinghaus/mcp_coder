# Step 5 — Split `tests/utils/test_pyproject_config.py` (94 tests)

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Do not touch any other step's
> files. Finish with all project checks passing, as one commit.

## Precondition
Collect-only on `tests/utils/test_pyproject_config.py` must report 94 tests before you edit
anything. If it reports a different number, write one line to `pr_info/.blocked.txt` and
stop.

Not to be confused with `tests/test_pyproject_config.py`. Do not touch that file.

## WHERE
- Modify `tests/utils/test_pyproject_config.py`.
- Create `tests/utils/test_pyproject_config_install.py`.

## WHAT
**To `test_pyproject_config_install.py`**, in original order:
- `MALFORMED_TOML = "this is not valid toml {{{"`: a **copy**. It also stays, because the
  classes that stay use it as well.
- `class TestGetGithubInstallConfig`
- `class TestGetInstallExtras`
- `_MALFORMED_POST_INSTALL_CHECKS`, `class TestGetPostInstallChecks`
- `_NON_TABLE_INSTALL`, `@pytest.mark.parametrize(...) class TestNonTableInstall`. The
  class-level mark moves with the class.
- `_NON_TABLE_GITHUB`, `@pytest.mark.parametrize(...) def test_github_install_config_non_table_raises`

**Stays in `test_pyproject_config.py`:**
- `MALFORMED_TOML`
- `TestGetLeftoverCheckTypeHints`, `TestGetFormatCode`, `TestGetPromptsConfigFiles`,
  `TestHasLegacyFormatCodeKey`
- `_NON_TABLE_IMPLEMENT`, `TestNonTableImplement`
- `TestLoadPyproject`
- `TestMalformedTomlRegression`. It still calls `get_github_install_config`,
  `get_install_extras` and `get_post_install_checks`, so those imports stay too.

## HOW
- Docstring of the new file: `"""Tests for the install settings of pyproject_config (install-from-github, extras, post-install checks)."""`
- The docstring of `test_pyproject_config.py` stays as it is.
- Imports: copy the full import block into the new file. Then run
  `run_ruff_fix(select=["F401"], target_directories=["tests/utils"])` and the formatter.
- Under `tests/`, only the two files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
create the new file: docstring + copied import block + copy of MALFORMED_TOML
cut each listed statement (with its constant above it) into the new file, in order
ruff F401 fix + format
collect-only over the 2 files == 94, else write one line to pr_info/.blocked.txt and stop
run the project's checks on the changed test files
```

## DATA
- Test count after the step: `test_pyproject_config.py` + `test_pyproject_config_install.py`
  = 94.
- Expected sizes: about 390 and 365 lines.
