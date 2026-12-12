# Step 1 — Split `tests/cli/commands/test_init.py` (31 tests)

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Do not touch any other step's
> files. Finish with all project checks passing, as one commit.

## Precondition
Collect-only on `tests/cli/commands/test_init.py` must report 31 tests before you edit
anything. If it reports a different number, write one line to `pr_info/.blocked.txt` and
stop.

## WHERE
- Modify `tests/cli/commands/test_init.py`.
- Create `tests/cli/commands/test_init_deploy_skills.py`.
- Create `tests/cli/commands/test_init_build_py.py`. It must stay in `tests/cli/commands/`
  because `_load_setup_module` resolves `Path(__file__).resolve().parents[3] / "setup.py"`.
- Add nothing to `tests/cli/commands/conftest.py`. Its autouse fixtures still apply because
  the new files are in the same folder.

## WHAT (moved verbatim, original order kept)
| Destination | Top-level statements |
|-------------|----------------------|
| `test_init_deploy_skills.py` | `class TestFindClaudeSourceDir`, `class TestHasAllSubdirs`, `class TestDeploySkills` |
| `test_init_build_py.py` | `def _load_setup_module() -> types.ModuleType`, `class TestBuildPyWithSkills` |
| `test_init.py` (stays) | `class TestInitCommand`, `class TestInitParser`, `class TestExecuteInitWithDeploy` |

`TestDeploySkills._make_source` and `TestExecuteInitWithDeploy._make_source` are separate
static methods. Each moves with its own class.

## HOW
- New module docstrings:
  - `test_init_deploy_skills.py`: `"""Tests for init's Claude source lookup and skill deployment."""`
  - `test_init_build_py.py`: `"""Tests for the setup.py build hook that bundles the .claude resources."""`
- The docstring of `test_init.py` stays as it is.
- Imports: copy the full import block of `test_init.py` into both new files. Then remove the
  unused ones with `run_ruff_fix(select=["F401"], target_directories=["tests/cli/commands"])`
  and run the formatter.
- Under `tests/`, only the three files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
create the two new files: docstring + copied import block
cut each listed statement from test_init.py, paste it into its destination
ruff F401 fix + format
collect-only over the 3 files == 31, else write one line to pr_info/.blocked.txt and stop
run the project's checks on the changed test files
```

## DATA
- Test count after the step: `test_init.py` + `test_init_deploy_skills.py` +
  `test_init_build_py.py` = 31.
- Expected sizes: about 320, 300 and 100 lines.
